import json
from odoo import http
from odoo.http import request
from werkzeug.wrappers import Response


class AIStreamingController(http.Controller):

    @http.route('/api/ai/stream', type='http', auth='public', methods=['POST'], csrf=False, cors='*')
    def stream_ai_response(self, **kwargs):
        try:
            print("🚀 [ODOO API] Voice Request Received from Agent!")

            # 1. Safely grab Form Data (Bypasses JSON-RPC crashes)
            session_id = int(kwargs.get('session_id', 0))
            user_text = kwargs.get('text', '')

            if not session_id or not user_text:
                print("❌ [ODOO API] Missing data in payload")
                return Response("Missing data", status=400)

            # 2. Grab the session securely
            session = request.env['ai.chat.session'].sudo().browse(session_id)

            if not session.exists():
                print("❌ [ODOO API] Chat Session Not Found")
                return Response("Session not found", status=404)

            print(f"🧠 [ODOO API] Processing for User: {session.user_id.name} | Query: '{user_text}'")

            # 3. Sudo Execute (Forces Odoo to act as the exact employee)
            response_data = session.with_user(session.user_id).action_get_ai_response_voice(
                session_id=session.id,
                text_prompt=user_text,
                is_livekit=True
            )

            clean_text = response_data.get('ai_text', 'Error generating response.')
            print("✅ [ODOO API] Response Generated! Streaming back to LiveKit...")

            def generate():
                words = clean_text.split(' ')
                for word in words:
                    yield word + ' '

            return Response(generate(), mimetype='text/plain')

        except Exception as e:
            print(f"❌ [ODOO API] FATAL ERROR: {str(e)}")
            return Response(str(e), status=500)