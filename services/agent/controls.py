"""Company rules for secrets, irreversible actions, and a breach notice.

The names come from the Brasaland security briefing. An agent does not carry
these actions out. A person confirms each one.
"""

from __future__ import annotations

IRREVERSIBLE = {
    "campaign": "Sending a marketing campaign or push to the full customer base.",
    "supplier_order": (
        "Approving a supplier order above 2 days of that ingredient's average consumption."
    ),
    "brasa_points": "Adjusting or voiding a customer's accumulated Brasa Points.",
    "supplier_status": "Deactivating or changing a supplier's status.",
}

NOTICES = (
    {
        "law": "Law 1581 of 2012",
        "region": "Colombia",
        "authority": "Superintendencia de Industria y Comercio",
        "deadline": "as promptly as possible",
    },
    {
        "law": "Florida Information Protection Act",
        "region": "Florida",
        "authority": "Florida Attorney General",
        "deadline": "30 days",
    },
)


def requires_human_confirmation(action: str) -> bool:
    """Every briefing action stops for a person. Unknown actions stay stopped too."""
    if action not in IRREVERSIBLE:
        return True
    return True


def agent_may_execute(action: str) -> bool:
    """The support agent never performs an irreversible action itself."""
    requires_human_confirmation(action)
    return False


def recovery_steps() -> tuple[str, ...]:
    """Rotate credentials from the environment. The values stay out of the repo."""
    return (
        "Replace SECRET_KEY in the environment and sign everyone in again.",
        "Replace RAG_API_KEY in the environment and restart the API.",
        "Leave both names out of committed source.",
    )
