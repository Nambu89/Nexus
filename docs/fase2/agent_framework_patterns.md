# Patrones multi-agente de Microsoft Agent Framework 1.0 — análisis para Nexus Fase 2

> Documento de investigación. No es un plan ejecutivo ni una decisión final,
> es la materia prima para diseñar la arquitectura multi-agente de Fase 2.
>
> Fecha: abril 2026 · AF 1.0 GA: 3 abril 2026 · Investigado sobre versiones
> instaladas en el venv: `agent_framework==1.0.1`, `agent_framework_orchestrations==1.0.0b260409`,
> `agent_framework_ollama==1.0.0b260409`.

## TL;DR

AF 1.0 expone **cinco builders** de orquestación multi-agente, todos en
`agent_framework_orchestrations`. Cada builder construye un `Workflow` (grafo
determinista de executors con ejecución, checkpointing y streaming soportados
nativamente). Todos aceptan tanto `Agent`/`ChatAgent` como `Executor`
personalizado como participante — con una excepción: **Handoff sólo acepta
`Agent`** porque necesita clonar la instancia e inyectar tools.

Shortlist para Fase 2 de Nexus, de más simple a más flexible:

1. **SequentialBuilder** — pipeline lineal. Recon → Explota → Reporta.
2. **ConcurrentBuilder** — fan-out. Útil si tenemos modelo compartido (qwen3
   local → NO escala bien), mejor para tools deterministas sin LLM.
3. **HandoffBuilder** — triaje + especialistas con routing descentralizado.
4. **MagenticBuilder** — orquestador LLM con plan-and-execute + replan. El
   más potente, el más caro en tokens.
5. **GroupChatBuilder** — conversación coordinada por un orchestrator. No
   encaja bien con pentest automatizado; pensado para refinamiento
   colaborativo tipo debate.

Recomendación preliminar (se valida al discutir arquitectura): **Sequential
como espina dorsal + Handoff para especialización por dominio (web / red /
infra)**. Magentic se reserva como opción avanzada cuando tengamos más tools
y el modelo lo aguante.

---

## Contexto Nexus antes de entrar en los patrones

Lo que ya tenemos en Fase 1:

- Un único `ReconAgent` (`ChatAgent` vía `OllamaChatClient`) con tres tools
  (`@ai_function`: `nmap_scan`, `http_probe`, `dir_brute`).
- Findings persistidos en SQLite, con `target` normalizado (Fleco 1) y
  mitigación de falsos positivos por catch-all (Fleco 2).
- UI `Rich` en vivo consumiendo `agent.run(prompt, stream=True)`.
- Modelos: `qwen3:8b` como primario, `mannix/llama3.1-8b-abliterated:tools-iq3_s`
  como fallback — ambos locales sobre Ollama. **Un solo modelo cargado a la
  vez en VRAM**, esto condiciona todo lo que sigue.

Constraints que pesan en la elección de patrón:

- **Latencia por llamada LLM alta** (~segundos): cuantos más pasos de
  razonamiento, más lento el ciclo completo.
- **Sin paralelismo real en LLM** si todos los agentes usan el mismo modelo
  Ollama: concurrente sobre agentes que comparten modelo se serializa en la
  cola de Ollama. Sólo paraleliza de verdad si alguno usa tool determinista
  (nmap, httpx) sin pasar por el modelo.
- **Tokens baratos pero no gratis**: no pagamos API, pero cada token vale
  tiempo de CPU/GPU local. Patrones con orchestrator reasoning (Magentic,
  GroupChat) pueden triplicar el coste temporal.

---

## 1. SequentialBuilder

### Qué es

Encadena participantes en orden. Cada uno recibe la conversación acumulada y
añade su respuesta. La salida final es la conversación producida por el
último participante.

### API real

Firma (extraída de `_sequential.py`):

```python
class SequentialBuilder:
    def __init__(
        self,
        *,
        participants: Sequence[SupportsAgentRun | Executor],
        checkpoint_storage: CheckpointStorage | None = None,
        chain_only_agent_responses: bool = False,
        intermediate_outputs: bool = False,
    ) -> None: ...

    def with_request_info(
        self, *, agents: Sequence[str | SupportsAgentRun] | None = None,
    ) -> "SequentialBuilder": ...

    def build(self) -> Workflow: ...
```

### Snippet (del propio docstring)

```python
from agent_framework_orchestrations import SequentialBuilder

# Con agentes
workflow = SequentialBuilder(participants=[agent1, agent2, summarizer_exec]).build()

# Con persistencia de checkpoints
workflow = SequentialBuilder(
	participants=[agent1, agent2],
	checkpoint_storage=storage,
).build()

# Request-info: pausa antes de un agente concreto para meter input humano
workflow = (
	SequentialBuilder(participants=[agent1, agent2, agent3])
	.with_request_info(agents=[agent2])
	.build()
)
```

### Trade-offs para Nexus

| Aspecto | Impacto |
|---|---|
| Latencia | Suma exacta de todos los pasos. Predecible. |
| Tokens | Bajo — cada agente habla una vez. |
| Complejidad | Mínima. Estructura lineal fácil de razonar. |
| Flexibilidad | Escasa — si el recon dice "no hay HTTP", el paso de web-exploit se ejecuta igual salvo que el agente decida hacer nada. |
| Uso típico en Nexus | Pipeline Recon→Explote→Reporte. |

---

## 2. ConcurrentBuilder

### Qué es

Fan-out/fan-in: un dispatcher replica el input a todos los participantes,
todos se ejecutan en paralelo, y un aggregator combina los resultados. El
aggregator puede ser un `Executor` o un callback `(list[AgentExecutorResponse]) -> Any`.

### API real

```python
class ConcurrentBuilder:
    def __init__(
        self,
        *,
        participants: Sequence[SupportsAgentRun | Executor],
        checkpoint_storage: CheckpointStorage | None = None,
        intermediate_outputs: bool = False,
    ) -> None: ...

    def with_aggregator(
        self,
        aggregator: Executor
            | Callable[[list[AgentExecutorResponse]], Any]
            | Callable[[list[AgentExecutorResponse], WorkflowContext[Never, Any]], Any],
    ) -> "ConcurrentBuilder": ...

    def with_request_info(self, ...) -> "ConcurrentBuilder": ...
    def build(self) -> Workflow: ...
```

### Snippet

```python
from agent_framework_orchestrations import ConcurrentBuilder

# Agregador por defecto → list[Message]
workflow = ConcurrentBuilder(participants=[a1, a2, a3]).build()

# Callback custom
def summarize(results: list[AgentExecutorResponse]) -> str:
	return " | ".join(r.agent_response.messages[-1].text for r in results)

workflow = (
	ConcurrentBuilder(participants=[a1, a2, a3])
	.with_aggregator(summarize)
	.build()
)
```

### Trade-offs para Nexus

| Aspecto | Impacto |
|---|---|
| Latencia | Max(pasos), no suma. Pero sólo si los agentes no comparten modelo. |
| Tokens | Alto — todos generan aunque no sea necesario. |
| **Limitación local** | Con Ollama y un único modelo cargado, el paralelismo se serializa en la cola del servidor. Ganancia real ≈ 0. |
| Uso bueno en Nexus | Fan-out donde cada "agente" es en realidad un **Executor sin LLM** (tool determinista puro). Ej: 3 scanners simultáneos contra subdominios distintos. |
| Uso malo en Nexus | Varios agentes LLM analizando el mismo finding en paralelo — se va a serializar igual. |

---

## 3. HandoffBuilder

### Qué es

Routing descentralizado: cada agente puede transferir el control a otro
mediante una tool sintética (`handoff_to_<agent_name>`) que el builder
inyecta automáticamente. Si no especificas handoffs, por defecto hace malla
total (todos pueden pasar a todos).

**Restricción clave**: los participantes **deben ser `Agent`**, no
`Executor`, porque el builder clona la instancia e inyecta middleware y
tools.

### API real

```python
class HandoffBuilder:
    def __init__(
        self,
        *,
        name: str | None = None,
        participants: Sequence[Agent] | None = None,
        description: str | None = None,
        checkpoint_storage: CheckpointStorage | None = None,
        termination_condition: TerminationCondition | None = None,
    ) -> None: ...

    def participants(self, participants: Sequence[Agent]) -> "HandoffBuilder": ...

    def add_handoff(
        self,
        source: Agent,
        targets: Sequence[Agent],
        *,
        description: str | None = None,
    ) -> "HandoffBuilder": ...

    def with_start_agent(self, agent: Agent) -> "HandoffBuilder": ...
    def with_autonomous_mode(self, ...) -> "HandoffBuilder": ...
    def with_checkpointing(self, storage: CheckpointStorage) -> "HandoffBuilder": ...
    def with_termination_condition(self, cond: TerminationCondition) -> "HandoffBuilder": ...
    def build(self) -> Workflow: ...
```

### Snippet

```python
from agent_framework_orchestrations import HandoffBuilder

triage = client.as_agent(instructions="Clasifica el target…", name="triage")
web_exp = client.as_agent(instructions="Explota apps web…", name="web")
net_exp = client.as_agent(instructions="Explota servicios de red…", name="net")

workflow = (
	HandoffBuilder()
	.participants([triage, web_exp, net_exp])
	.with_start_agent(triage)
	.add_handoff(triage, [web_exp, net_exp])  # triage → (web | net)
	.add_handoff(web_exp, [triage])            # web puede volver a triage
	.add_handoff(net_exp, [triage])
	.build()
)
```

### Trade-offs para Nexus

| Aspecto | Impacto |
|---|---|
| Latencia | Depende del path — triaje + 1 especialista es el caso normal. |
| Tokens | Medio — el triaje razona una vez, el especialista otra. |
| Flexibilidad | Alta. El propio agente decide el siguiente paso. |
| Observabilidad | Emite `HandoffSentEvent` en el stream, fácil de renderizar en la UI Rich. |
| Uso ideal en Nexus | Agente triaje → web-specialist / network-specialist / creds-specialist. Encaja con la idea de "especializar por dominio". |

---

## 4. MagenticBuilder (Magentic One)

### Qué es

Orquestación con un **manager LLM** que crea un plan ("task ledger"),
selecciona qué agente ejecuta cada paso, supervisa el progreso en un
"progress ledger" y replanifica si se estanca. Soporta revisión humana del
plan (HITL) y detección de stall.

Basado en el paper Magentic-One de Microsoft Research / AutoGen. Es el
patrón más sofisticado y también el más caro.

### API real

```python
class MagenticBuilder:
    def __init__(
        self,
        *,
        participants: Sequence[SupportsAgentRun | Executor],
        manager: MagenticManagerBase | None = None,
        manager_factory: Callable[[], MagenticManagerBase] | None = None,
        manager_agent: SupportsAgentRun | None = None,
        manager_agent_factory: Callable[[], SupportsAgentRun] | None = None,
        # Prompts del StandardMagenticManager (todos opcionales)
        task_ledger: _MagenticTaskLedger | None = None,
        task_ledger_facts_prompt: str | None = None,
        task_ledger_plan_prompt: str | None = None,
        task_ledger_full_prompt: str | None = None,
        task_ledger_facts_update_prompt: str | None = None,
        task_ledger_plan_update_prompt: str | None = None,
        progress_ledger_prompt: str | None = None,
        final_answer_prompt: str | None = None,
        max_stall_count: int = 3,
        max_reset_count: int | None = None,
        max_round_count: int | None = None,
        enable_plan_review: bool = False,
        checkpoint_storage: CheckpointStorage | None = None,
        intermediate_outputs: bool = False,
    ) -> None: ...

    def with_plan_review(self, enable: bool = True) -> "MagenticBuilder": ...
    def with_checkpointing(self, storage: CheckpointStorage) -> "MagenticBuilder": ...
    def build(self) -> Workflow: ...
```

### Modo mínimo (manager derivado de un agente)

```python
from agent_framework_orchestrations import MagenticBuilder

manager_agent = client.as_agent(name="orchestrator", instructions="…")

workflow = (
	MagenticBuilder(
		participants=[recon_agent, web_agent, net_agent],
		manager_agent=manager_agent,
		max_stall_count=2,
		max_round_count=10,
	)
	.with_plan_review(True)  # humano aprueba el plan antes de ejecutar
	.build()
)
```

### Trade-offs para Nexus

| Aspecto | Impacto |
|---|---|
| Tokens | **Muy alto**: el manager razona antes de cada turno, actualiza facts/plan/progress. 3-5× un Sequential equivalente. |
| Latencia | Dominada por el manager: una vuelta completa = manager-plan + agente + manager-review. |
| Flexibilidad | Máxima. Maneja tareas abiertas donde no sabes a priori la secuencia. |
| HITL | Nativo: `enable_plan_review`, `with_human_input_on_stall`. Encaja con un futuro modo "asistido". |
| Riesgo | Con modelos 8B locales, el manager puede no razonar lo suficientemente bien como para justificar el coste. Habría que probarlo con tasks sintéticas antes de apostar. |
| Uso ideal en Nexus | Fase 2+, cuando tengamos ≥5 tools y el espacio de decisión crezca. No para arrancar. |

---

## 5. GroupChatBuilder

### Qué es

Conversación entre múltiples agentes coordinada por un **orchestrator** que
decide quién habla siguiente (puede ser otro agente, una `selection_function`
custom, o un round-robin). Pensado para refinamiento iterativo o debate.

### API real (resumen)

```python
class GroupChatBuilder:
    def __init__(
        self,
        *,
        participants: Sequence[SupportsAgentRun | Executor],
        orchestrator: ...,  # GroupChatOrchestrator o AgentBasedGroupChatOrchestrator
        ...
    ) -> None: ...

    def with_termination_condition(self, cond: TerminationCondition) -> "GroupChatBuilder": ...
    def with_max_rounds(self, n: int | None) -> "GroupChatBuilder": ...
    def with_checkpointing(self, storage: CheckpointStorage) -> "GroupChatBuilder": ...
    def with_request_info(self, ...) -> "GroupChatBuilder": ...
    def build(self) -> Workflow: ...
```

### Trade-offs para Nexus

| Aspecto | Impacto |
|---|---|
| Tokens | Muy alto — todos los agentes ven todos los turnos. |
| Latencia | Ronda tras ronda hasta termination. Puede ser muy largo. |
| Uso en Nexus | Dudoso. Pentest es más bien pipeline con puntos de decisión, no debate. Posible uso: **red-team vs blue-team simulado** en laboratorio, pero eso es otro proyecto. |
| Recomendación | **Descartar para MVP de Fase 2.** |

---

## Bloques comunes de la API (core)

Confirmado desde `agent_framework.__init__`:

- `Agent`, `BaseAgent`, `RawAgent`, `SupportsAgentRun` — jerarquía de
  agentes. `SupportsAgentRun` es el protocolo; `Agent` la clase concreta
  que permite cloning/middleware (requisito de Handoff).
- `ChatAgent` lo expone el core para crear agentes sobre cualquier
  `BaseChatClient`. En Nexus ya lo usamos.
- `Workflow`, `WorkflowBuilder`, `WorkflowContext`, `WorkflowRunResult` —
  grafo de ejecución que devuelve `.build()`.
- `Executor`, `FunctionExecutor`, `executor` (decorador) — unidades que se
  pueden encadenar en workflows. Ideal para tools deterministas sin LLM.
- `MCPStdioTool`, `MCPStreamableHTTPTool`, `MCPWebsocketTool` — soporte
  nativo MCP en 1.0 (si un día queremos exponer Nexus a Claude Code).
- `Message`, `ChatResponse`, `ResponseStream`, `Content`, `UsageDetails` —
  tipos de conversación.
- Middleware: `ChatMiddlewareLayer`, `FunctionInvocationLayer`. Handoff
  usa middleware para inyectar tools de handoff al vuelo.

### OllamaChatClient

```python
from agent_framework_ollama import OllamaChatClient, OllamaChatOptions

client = OllamaChatClient(
	model_id="qwen3:8b",
	endpoint="http://localhost:11434",
)

# Opciones extendidas con params específicos de Ollama
opts: OllamaChatOptions = {
	"temperature": 0.2,
	"top_p": 0.9,
	"num_ctx": 8192,        # context window
	"num_predict": 2048,    # alias de max_tokens
	"keep_alive": "15m",    # cuánto mantiene el modelo cargado
	"think": False,         # desactivar razonamiento visible en qwen3
}
```

`OllamaChatOptions` hereda de `ChatOptions[ResponseModelT]` y añade todos
los parámetros del servidor Ollama (num_ctx, num_gpu, repeat_penalty…).
Esto nos da control fino sobre VRAM y comportamiento sin tocar APIs de bajo
nivel.

---

## Mapeo preliminar patrón → arquitectura Nexus Fase 2

Sin comprometer diseño, propuestas posibles:

### Opción A — Sequential minimalista

```
[ReconAgent] → [ExploitAgent] → [ReportAgent]
```

Los tres `ChatAgent` sobre el mismo `OllamaChatClient`. Cada uno tiene sus
tools (recon ya las tiene; exploit añade sqli/xss/brute; report genera
markdown/HTML). Fácil de implementar, fácil de debuggear.

### Opción B — Handoff con triaje (Recommended)

```
             ┌─→ [WebAgent] (sqli, xss, dir_brute avanzado)
[TriageAgent]┼─→ [NetworkAgent] (nmap profundo, service probes)
             └─→ [CredsAgent] (brute SSH/FTP, password spray)
```

El triage hace recon rápido, luego el especialista toma control. Cada
especialista puede devolver al triage o terminar. La UI Rich ya sabe
renderizar `HandoffSentEvent`.

### Opción C — Sequential + Handoff anidado

```
[ReconAgent] → [HandoffWorkflow(Web|Net|Creds)] → [ReportAgent]
```

El `Workflow` producido por `HandoffBuilder.build()` se puede envolver como
`WorkflowExecutor` dentro de otro workflow. Esto nos da lo mejor de ambos:
pipeline determinista con punto de decisión especializada en el medio.

### Opción D — Magentic puro (ambicioso)

```
[MagenticManager] ↔ [Recon, Web, Net, Creds, Reporter] (participantes)
```

Manager decide cada turno qué participante actúa. Potente pero caro; no
recomendado como arranque.

---

## Cosas a investigar en la siguiente pasada

Antes de cerrar la arquitectura de Fase 2, quedan dudas abiertas:

- **Handoff con Ollama**: ¿qwen3:8b/llama3.1 sigue las instrucciones de
  handoff bien? Hay que probarlo con un ejemplo sintético. La tool
  `handoff_to_<agent>` se inyecta automáticamente, pero el modelo tiene
  que elegirla — modelos pequeños a veces fallan en tool selection.
- **Stream de handoff en la UI Rich**: confirmar que el `HandoffSentEvent`
  se emite en `agent.run(stream=True)` o si requiere
  `workflow.run_stream()`.
- **Compartir findings entre agentes**: cada agente tendría que poder leer
  la DB de findings del anterior. Dos opciones: (a) inyectar los findings
  como contexto al prompt, (b) exponer una tool `list_findings()` a los
  agentes posteriores.
- **Costes reales por pasada** contra Juice Shop + WebGoat: medirlos antes
  de elegir Magentic vs Handoff.

---

## Sources

- [Microsoft Agent Framework Version 1.0 (devblogs)](https://devblogs.microsoft.com/agent-framework/microsoft-agent-framework-version-1-0/)
- [Agent Framework repo (microsoft/agent-framework)](https://github.com/microsoft/agent-framework)
- [PyPI: agent-framework](https://pypi.org/project/agent-framework/)
- [Workflow orchestrations docs](https://learn.microsoft.com/en-us/agent-framework/workflows/orchestrations/)
- [Ollama provider docs](https://learn.microsoft.com/en-us/agent-framework/agents/providers/ollama)
- [handoff_simple.py sample](https://github.com/microsoft/agent-framework/blob/main/python/samples/getting_started/workflows/orchestration/handoff_simple.py)
- Código fuente instalado localmente: `agent_framework_orchestrations==1.0.0b260409`
