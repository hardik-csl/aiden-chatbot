from odoo import models, fields, api


class AIUserJourney(models.Model):
    _name = 'ai.user.journey'
    _description = 'AI Onboarding Tracker'

    # Links this record to a specific employee/user
    user_id = fields.Many2one('res.users', string='Employee', required=True, ondelete='cascade')

    # Tracking Checkboxes
    is_onboarding_completed = fields.Boolean(string='Onboarding Complete', default=False)
    has_accepted_policies = fields.Boolean(string='Policies Accepted', default=False)
    has_setup_portal = fields.Boolean(string='Portal Setup Complete', default=False)

    # Tracks where they left off
    current_onboarding_step = fields.Selection([
        ('greet', 'Greeting'),
        ('company', 'Company Info'),
        ('policies', 'Policies'),
        ('portal', 'Portal Setup'),
        ('tasks', 'Daily Tasks'),
        ('qa', 'Q&A'),
        ('end', 'Completed')
    ], string='Current Step', default='greet')

    _sql_constraints = [
        ('unique_user_journey', 'unique(user_id)', 'An employee can only have one AI journey record!')
    ]