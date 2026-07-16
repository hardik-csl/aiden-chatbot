from odoo import fields, models

class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    openai_api_key_csl = fields.Char(
        string="OpenAI API Key",
        config_parameter='odoo_openai.api_key',
        help="Paste your OpenAI Secret Key here."
    )
    gemini_api_key_csl = fields.Char(
        string="Gemini API Key",
        config_parameter='odoo_openai.gemini_api_key',
        help="Paste your Gemini API key here for fallback generation."
    )
    gemini_model_csl = fields.Char(
        string="Gemini Model",
        config_parameter='odoo_openai.gemini_model',
        default="gemini-2.5-flash",
        help="Fallback Gemini model used when OpenAI is temporarily unavailable."
    )
