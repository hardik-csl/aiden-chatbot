from odoo import models, fields, api


class AILearningJourney(models.Model):
    _name = 'ai.learning.journey'
    _description = 'Universal AI Training & Journey Tracker'

    # 1. Global User Link
    user_id = fields.Many2one('res.users', string='Employee', required=True, ondelete='cascade')

    # 2. Global Behavior & Onboarding
    is_general_onboarding_done = fields.Boolean(string="General Onboarding Complete", default=False)
    behavior_score = fields.Float(string="AI Interaction Rating", default=100.0)

    # 3. Dynamic Department Track
    department_track = fields.Selection([
        ('unassigned', 'Unassigned'),
        ('sales_odoo', 'Sales - Odoo'),
        ('sales_sfdc', 'Sales - Salesforce'),
        ('hr_general', 'HR - General Onboarding'),
        ('it_support', 'IT - Support Tech')
    ], string="Active Training Track", default='unassigned')

    # 4. Universal Progress Tracker
    current_phase = fields.Integer(string="Current Phase", default=1)
    current_module = fields.Char(string="Current Module", default="1.1")
    current_part = fields.Integer(string="Current Part", default=0) 

    # 5. The Token Saver
    context_summary = fields.Text(string="Conversation Summary")

    # 6. Certifications & Data
    roleplay_passed = fields.Boolean(string="Final Simulation Passed", default=False)
    quiz_scores = fields.Json(string="Quiz Scores")

    # 7. Dynamic Roleplay Scenario
    roleplay_scenario = fields.Text(string="Active Roleplay Scenario")
    roleplay_persona = fields.Char(string="Roleplay Persona")

    _sql_constraints = [
        ('unique_user_track', 'unique(user_id, department_track)', 'A user can only have one active journey per track!')
    ]