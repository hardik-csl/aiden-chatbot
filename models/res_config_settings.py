from odoo import fields, models

class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    openai_api_key_csl = fields.Char(
        string="OpenAI API Key",
        config_parameter='odoo_openai.api_key',
        help="Paste your OpenAI Secret Key here."
    )