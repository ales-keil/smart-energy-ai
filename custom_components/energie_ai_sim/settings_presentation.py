"""Lossless presentation metadata for the native settings panel (N14-02).

The persisted schema, revision groups, HA entities, validators and controller
remain authoritative in their existing modules. These labels/categories are
not permissions, defaults, migrations, or an alternative settings store.
"""
from collections import Counter

# Original 42 plus two opt-in settings, each in exactly one group.
# AI group exposes configured policies and manual fallback values; an
# existing learned estimate is separate from the persisted user value.
SETTING_GROUPS = {
    'basic': (
        'ai_autonomy', 'battery_saving', 'nabijeni_kw', 'prodej_kw', 'min_soc', 'dum_rezerva_soc',
        'rezerva_dum', 'nakup_cena', 'cena_vt', 'min_cena',
        'min_vysledek_kc', 'auto_doplnit', 'auto_doplnit_minuta',
        'notify_plan', 'notify_odchylka', 'notify_sale_end', 'tyden95', 'weekly_target_soc',
    ),
    'advanced': (
        'ekonomika', 'battery_saving_budget', 'sale_duration', 'strategie_nabijeni', 'hystereze_prodeje',
        'pred_koncem_nt', 'nocni_cil_soc', 'nt_do99', 'nocni_dve_faze',
        'weekly_policy', 'weekly_interval_days', 'weekly_start_minute', 'weekly_end_minute', 'notify_navrat', 'odchylka_soc',
    ),
    'ai': (
        'kapacita', 'ucinnost_cyklu', 'ucinnost', 'spotreba_kw',
        'nocni_rezerva_min', 'vykon_rezim', 'strategie_prodeje',
        'rezerva_rezim', 'spotreba_rezim', 'bms_plan', 'test_nabijeni',
        'prepocet_interval', 'odchylka_auto', 'odchylka_rezim',
        'prepocet_behem', 'prepocet_po', 'prepocet_vstupy',
    ),
    'diagnostics': ('logovani', 'export_obdobi'),
}

# Existing independent mode cards remain separate, including their
# technical parameters. These are not 24 extra battery-AI settings.
MODE_GROUPS = {
    # Rendered by the dedicated three-position battery control, not a second parameter input.
    'battery_ai': ('battery_ai_policy',),
    'auto_nt': ('auto_nt_target', 'auto_nt_hysteresis', 'auto_nt_stop',
                'auto_nt_restart'),
    'auto_fve': ('auto_fve_target', 'auto_fve_min', 'auto_fve_hysteresis'),
    'auto_grid': ('auto_grid_target',),
    'manual_sale': ('sale_low_soc', 'sale_power', 'sale_after',
                    'sale_min_soc', 'sale_min_price', 'sale_minutes',
                    'sale_from', 'sale_to', 'sale_soc_limit',
                    'sale_price_limit', 'sale_duration_limit', 'sale_window'),
    'manual_charge': ('charge_from', 'charge_to', 'charge_target', 'charge_kw'),
}

# Semantic positions, NOT a new ordinal ranking of these policies.
# A slider index is only an index into the authoritative SELECT list.
# All five charge/sale strategies and all four economic policies survive.
COMBINED_FIELDS = {'daily_extension': ('auto_doplnit', 'auto_doplnit_minuta')}


def _coverage(groups, expected):
    counts = Counter(k for keys in groups.values() for k in keys)
    return set(counts) == set(expected) and all(v == 1 for v in counts.values())


def presentation_schema():
    """Fresh JSON-compatible presentation metadata, never used to store data."""
    return {
        'groups': {k: list(v) for k, v in SETTING_GROUPS.items()},
        'mode_groups': {k: list(v) for k, v in MODE_GROUPS.items()},
        'combined': {k: list(v) for k, v in COMBINED_FIELDS.items()},
    }
