"""Single, deterministic arbitration matrix for Smart Energy AI 1.3.3.

This module decides priority, NOT actuator safety or permission to write.
The result is a pure intent, not a physical write. All compatibility candidates
still require the native runtime's physical checks and durable snapshot.
"""

MODES = (
    "manual_sale", "auto_grid", "auto_fve", "auto_nt",
    "house_nt", "manual_charge", "battery_ai",
)
CAR_MODES = ("auto_grid", "auto_fve", "auto_nt")

# These resources are descriptive, not a bypass around the physical gateway.
RESOURCES = {
    "manual_sale": ("deye", "low_soc", "export", "zappi"),
    "auto_grid": ("zappi", "low_soc"),
    "auto_fve": ("zappi",),
    "auto_nt": ("zappi", "low_soc"),
    "house_nt": ("low_soc",),
    "manual_charge": ("deye",),
    "battery_ai": ("deye",),
}


def resolve(requested):
    """Return policy rank and only *candidate* co-owners.

    Runtime safety invariants:
      * Manual sale is exclusive; no other mode may share its snapshot.
      * Only one car mode is valid at once.
      * A car may share the house reserve; its actual Low SOC write must agree.
      * A battery charge may share a car only AFTER the measured Grid and Deye checks,
        six Deye register readbacks and fresh measured power.
      * House protection remains primary, and compatible charging may share its Low SOC snapshot.
      * A manual charge window outranks battery AI.
      * The gateway, never this function, owns physical writes and recovery.
    """
    if not isinstance(requested, dict) or set(requested) - set(MODES):
        raise ValueError("Invalid priority input")
    if any(type(v) is not bool for v in requested.values()):
        raise ValueError("Priority requests must be bool")
    active = tuple(k for k in MODES if requested.get(k, False))
    cars = tuple(k for k in CAR_MODES if requested.get(k, False))
    if len(cars) > 1:
        raise ValueError("Only one car mode can claim Zappi")
    primary = active[0] if active else None
    car = cars[0] if cars else None
    charge = (
        "manual_charge" if requested.get("manual_charge") else
        "battery_ai" if requested.get("battery_ai") else None
    )
    compatible = []
    deferred = {}
    if primary == "manual_sale":
        deferred = {k: "Výhradní ruční prodej" for k in active if k != primary}
    elif car:
        if requested.get("house_nt"):
            compatible.append("house_nt")
        if charge:
            # Proposal only. The physical gateway may deny this combination.
            compatible.append(charge)
            deferred[charge] = "Souběh po ověření Deye a měření Grid"
        if charge == "manual_charge" and requested.get("battery_ai"):
            deferred["battery_ai"] = "Přednost ručního nabití"
    elif primary == "house_nt":
        if charge:
            compatible.append(charge)
            deferred[charge] = "Souběh při zachování ochrany domácnosti NT"
        for k in ("manual_charge", "battery_ai"):
            if requested.get(k) and k != charge:
                deferred[k] = "Přednost ručního nabití"
    elif primary == "manual_charge" and requested.get("battery_ai"):
        deferred["battery_ai"] = "Přednost ručního nabití"
    return {
        "primary": primary,
        "car": car,
        "active": active,
        "candidate_coowners": tuple(compatible),
        "deferred": deferred,
        "exclusive": primary == "manual_sale",
    }
