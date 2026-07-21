from odoo import fields, models

class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    gemini_api_key_csl = fields.Char(
        string="Gemini API Key",
        config_parameter='odoo_openai.gemini_api_key',
        help="Paste your Gemini API key here for chat generation."
    )
    gemini_model_csl = fields.Char(
        string="Gemini Model",
        config_parameter='odoo_openai.gemini_model',
        default="gemini-2.5-flash",
        help="Gemini model used for chat generation."
    )
