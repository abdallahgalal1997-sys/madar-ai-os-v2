"""Read-only tenant configuration snapshot, with existing write authority unchanged."""
from madar import core, master_access, master_workspace, branding, commercial, stock_custody, fieldwork, growth, performance, visit_location, location, followups


def snapshot(db, company, user, role):
    core.require_role(role, 'owner')
    week = str(fieldwork.week_start(fieldwork.today()))
    visit_target, reps = growth.targets(db, company, None, week)
    tracking = location.policy(db, company)
    access = master_access.active(db, company)
    workspace = master_workspace.active(db, company)
    return {
        'flow': core.current_flow(db, company),
        'commercial': commercial.policy(db, company),
        'stock_approval': stock_custody.approval_required(db, company),
        'week': week, 'visit_target': visit_target,
        'performance': performance.policy_at(db, company, '', week) or performance.ZERO.copy(),
        'rep_targets': reps,
        'visit_location_required': visit_location.required(db, company),
        'visit_radius': visit_location.RADIUS_METERS,
        'tracking': {k: tracking[k] for k in ('version','enabled','entry_radius','exit_radius')},
        'automatic_followups': followups.enabled(db, company),
        'modules': access['config']['modules'], 'access_version': access['version'],
        'workspace_version': workspace['version'], 'workspace': workspace['config'].get('_settings', master_workspace.settings_defaults()),
        'branding': branding.settings(db, company),
    }
