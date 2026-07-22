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
        default="gemini-3.5-flash",
        help="Gemini model used for chat generation."
    )
    groq_api_key_csl = fields.Char(
        string="Groq API Key",
        config_parameter='odoo_openai.groq_api_key',
        help="Paste your Groq API key here for fallback chat generation."
    )
    groq_model_csl = fields.Char(
        string="Groq Model",
        config_parameter='odoo_openai.groq_model',
        default="llama-3.3-70b-versatile",
        help="Groq model used for fallback chat generation."
    )
