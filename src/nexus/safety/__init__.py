"""Safety policy-gateway: enforcement de líneas rojas en código (D-001..D-008)."""
from nexus.safety.gateway import GuardError, guard
from nexus.safety.policy import Risk

__all__ = ["GuardError", "Risk", "guard"]
