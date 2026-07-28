{
    'name': 'Gemini Chat - ChatGPT Style',
    'version': '17.0.1.0.0',
    'category': 'Productivity',
    'summary': 'Full-screen AI Chat interface with sidebar tabs',
    'author': 'Mohd Sohail',
    'depends': ['base', 'web', 'project'],
    'external_dependencies': {
        'python': [
            'langchain',
            'langgraph',
            'langchain-groq',
            'langchain-google-genai',
            'google-genai',
            'chromadb',
            'pypdf',
            'sentence-transformers',
            'psutil'
        ],
    },
    'data': [
        'security/security_groups.xml',
        'security/ir.model.access.csv',
        'security/ai_chat_security.xml',
        'data/ir_cron.xml',
        'views/res_config_settings_views.xml',
        'views/ai_chat_menus.xml',
        'views/knowledge_document_views.xml',
        'views/knowledge_management_views.xml',
    ],
    'assets': {
    'web.assets_backend': [
        'odoo_openai_chat/static/src/components/**/*',
    ],
},
    'installable': True,
    'application': True,
    'license': 'LGPL-3',
}
