from odoo import fields, models


class AIKnowledgeDocument(models.Model):
    _name = 'ai.knowledge.document'
    _description = 'Knowledge Document'
    _order = 'name'

    name = fields.Char(string='Document Name', required=True)
    description = fields.Text(string='Description')
    datas = fields.Binary(string='File', attachment=True)
    file_name = fields.Char(string='File Name')
    active = fields.Boolean(string='Active', default=True)
