import json
import logging
import os
import psutil
import re
import shutil
import subprocess
import sys
from pathlib import Path

from odoo import http, fields, _
from odoo.exceptions import AccessError, UserError
from odoo.http import request

logger = logging.getLogger(__name__)


_WARNING_RE = re.compile(r"^(.*Warning:.*)$", re.MULTILINE)
_KB_FOLDER = Path(__file__).resolve().parent.parent / "mentor_brain" / "knowledge_base"
_INGEST_SCRIPT = Path(__file__).resolve().parent.parent / "mentor_brain" / "ingest.py"
_REQUIRED_IMPORTS = ("langchain_core", "pypdf", "sentence_transformers")


def _clean_ingest_details(details):
    details = _WARNING_RE.sub("", details).strip()
    if "Traceback (most recent call last):" in details:
        traceback_tail = details.split("Traceback (most recent call last):", 1)[-1].strip()
        last_line = traceback_tail.splitlines()[-1].strip() if traceback_tail else details
        details = last_line or details
    return details


def _python_can_ingest(python: str) -> bool:
    check_script = ";".join(
        f"import {module}" for module in _REQUIRED_IMPORTS
    )
    try:
        completed = subprocess.run(
            [python, "-c", check_script],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        return completed.returncode == 0
    except Exception:
        return False


def _resolve_relative_path(file_name: str) -> str | None:
    for root, _dirs, files in os.walk(_KB_FOLDER):
        if file_name in files:
            full_path = os.path.join(root, file_name)
            return os.path.relpath(full_path, _KB_FOLDER.parent)
    return None


def _find_suitable_python() -> str:
    if _python_can_ingest(sys.executable):
        return sys.executable

    candidates = []
    venv_root = os.environ.get("VIRTUAL_ENV")
    if venv_root:
        venv_candidate = Path(venv_root) / "bin" / "python"
        if venv_candidate.exists():
            candidates.append(str(venv_candidate))

    project_dir = Path(__file__).resolve().parent.parent
    for rel in [".venv", "venv"]:
        local_candidate = project_dir / rel / "bin" / "python"
        if local_candidate.exists():
            candidates.append(str(local_candidate))

    path_candidates = ["python3", "python"]
    candidates.extend(path_candidates)

    for candidate in candidates:
        if _python_can_ingest(candidate):
            return candidate

    return sys.executable


def _trigger_ingestion(file_name: str | None = None, *, async_mode: bool = False):
    if not _INGEST_SCRIPT.exists():
        raise UserError(_("Ingestion script not found."))
    python = _find_suitable_python()
    cmd = [python, str(_INGEST_SCRIPT)]
    if file_name:
        cmd.extend(["--file", file_name])

    if async_mode:
        try:
            subprocess.Popen(
                cmd,
                cwd=str(_INGEST_SCRIPT.parent.parent),
                start_new_session=True,
                close_fds=True,
            )
        except Exception as exc:
            raise UserError(_("Failed to start ingestion: %s") % str(exc)) from exc
        return True

    try:
        completed = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            cwd=str(_INGEST_SCRIPT.parent.parent),
            timeout=600,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise UserError(_("The knowledge base ingestion timed out.")) from exc

    if completed.returncode != 0:
        details = completed.stderr.strip() or completed.stdout.strip() or "Unknown error."
        details = _clean_ingest_details(details)
        raise UserError(_("Knowledge base ingestion failed. %s") % details)

    return completed.stdout.strip()


class KnowledgeManagementController(http.Controller):

    @http.route("/kb/api/documents", type="json", auth="user", methods=["POST"], csrf=False)
    def list_documents(self, search=None, status=None, sort_by="upload_date", sort_order="desc", limit=100, offset=0):
        if not request.env.user.has_group("odoo_openai_chat.group_open_ai_admin"):
            raise AccessError(_("Only Knowledge Base Admins can manage documents."))

        domain = []
        if search:
            domain.append(("name", "ilike", search))
        if status:
            domain.append(("ingestion_status", "=", status))

        order = f"{sort_by} {sort_order}"
        docs = request.env["ai.knowledge.document"].sudo().search_read(
            domain,
            ["name", "file_name", "upload_date", "uploaded_by", "ingestion_status", "file_size", "mime_type", "id"],
            limit=limit,
            offset=offset,
            order=order,
        )
        total = request.env["ai.knowledge.document"].sudo().search_count(domain)
        return {"documents": docs, "total": total}

    @http.route("/kb/api/upload", type="http", auth="user", methods=["POST"], csrf=False)
    def upload_document(self, **post):
        try:
            return self._upload_document_impl(**post)
        except Exception as exc:
            return request.make_response(
                json.dumps({"error": str(exc)}),
                headers=[("Content-Type", "application/json")],
                status=500,
            )

    def _upload_document_impl(self, **post):
        if not request.env.user.has_group("odoo_openai_chat.group_open_ai_admin"):
            raise AccessError(_("Only Knowledge Base Admins can manage documents."))

        upload_files = request.httprequest.files.getlist("files[]")
        if not upload_files:
            logger.info("KB upload rejected: no files in request")
            return request.make_response(
                json.dumps({"error": _("No files selected.")}),
                headers=[("Content-Type", "application/json")],
                status=400,
            )

        results = []
        for uploaded in upload_files:
            target_path = None
            document = None
            try:
                file_name = uploaded.filename
                mime_type = uploaded.content_type or "application/octet-stream"
                logger.info("KB upload started: original_name=%s mime=%s", file_name, mime_type)

                target_path = _KB_FOLDER / file_name
                if target_path.exists():
                    stem = target_path.stem
                    suffix = target_path.suffix
                    counter = 1
                    while target_path.exists():
                        target_path = _KB_FOLDER / f"{stem}-{counter}{suffix}"
                        counter += 1
                    file_name = target_path.name

                if hasattr(uploaded, "stream"):
                    with uploaded.stream as stream, open(target_path, "wb") as f:
                        shutil.copyfileobj(stream, f, length=1024 * 1024)
                elif hasattr(uploaded, "read"):
                    with open(target_path, "wb") as f:
                        shutil.copyfileobj(uploaded, f, length=1024 * 1024)
                else:
                    raise UserError(_("Cannot read uploaded file."))

                actual_size = target_path.stat().st_size
                if actual_size == 0:
                    logger.warning("KB upload skipped zero-byte write: resolved_name=%s path=%s", file_name, target_path)
                    raise UserError(_("Uploaded file is empty after write."))
                logger.info("KB file saved: resolved_name=%s size=%s path=%s", file_name, actual_size, target_path)

                document = request.env["ai.knowledge.document"].sudo().create({
                    "name": file_name,
                    "file_name": file_name,
                    "datas": False,
                    "mime_type": mime_type,
                    "file_size": actual_size,
                    "upload_date": fields.Datetime.now(),
                    "uploaded_by": request.env.user.id,
                    "ingestion_status": "pending",
                    "ingested": False,
                })
                logger.info("KB document created: doc_id=%s name=%s", document.id, document.file_name)

                try:
                    available_memory = psutil.virtual_memory().available
                    if available_memory < 1.2 * 1024 * 1024 * 1024:
                        logger.warning("KB ingestion deferred: low memory (%d MB available) for doc_id=%s name=%s", available_memory // (1024 * 1024), document.id, document.file_name)
                        results.append({"id": document.id, "name": document.file_name, "status": "pending"})
                    else:
                        _trigger_ingestion(file_name=file_name, async_mode=True)
                        logger.info("KB ingestion started (async): doc_id=%s name=%s", document.id, document.file_name)
                        results.append({"id": document.id, "name": document.file_name, "status": "pending"})
                except Exception as ingestion_exc:
                    document.sudo().write({
                        "ingestion_status": "failed",
                        "ingestion_error": str(ingestion_exc),
                        "ingested": False,
                    })
                    logger.error("KB ingestion start failed: doc_id=%s name=%s error=%s", document.id, document.file_name, str(ingestion_exc))
                    results.append({"id": document.id, "name": document.file_name, "status": "failed", "error": str(ingestion_exc)})
            except Exception as exc:
                import traceback
                error_message = str(exc)
                error_traceback = traceback.format_exc()
                if target_path is not None and target_path.exists():
                    try:
                        target_path.unlink()
                    except Exception:
                        pass
                if document is not None:
                    try:
                        document.sudo().write({
                            "ingestion_status": "failed",
                            "ingestion_error": f"{error_message}\n{error_traceback}",
                            "ingested": False,
                        })
                    except Exception:
                        pass
                logger.error("KB upload failed: original_name=%s resolved_name=%s error=%s", uploaded.filename, file_name, error_message)
                results.append({"name": uploaded.filename or "unknown", "status": "failed", "error": error_message, "traceback": error_traceback})

        logger.info("KB upload finished: results=%s", results)
        return request.make_response(
            json.dumps({"results": results}),
            headers=[("Content-Type", "application/json")],
        )

    @http.route("/kb/api/document/<int:document_id>", type="json", auth="user", methods=["DELETE"], csrf=False)
    def delete_document(self, document_id):
        if not request.env.user.has_group("odoo_openai_chat.group_open_ai_admin"):
            raise AccessError(_("Only Knowledge Base Admins can manage documents."))

        document = request.env["ai.knowledge.document"].sudo().browse(document_id)
        if not document.exists():
            raise UserError(_("Document not found."))

        file_name = document.file_name
        kb_path = _KB_FOLDER / file_name
        try:
            if kb_path.exists():
                kb_path.unlink()
        except Exception as exc:
            raise UserError(_("Failed to delete physical file: %s") % str(exc))

        relative_path = _resolve_relative_path(file_name)
        db_path = _INGEST_SCRIPT.parent / "chroma_db" / "index.json"
        try:
            if db_path.exists():
                records = json.loads(db_path.read_text(encoding="utf-8"))
                records = [
                    r for r in records
                    if r.get("metadata", {}).get("source") != file_name
                    and r.get("metadata", {}).get("relative_path") not in (None, file_name, f"knowledge_base/{file_name}", relative_path)
                ]
                db_path.write_text(json.dumps(records, ensure_ascii=False), encoding="utf-8")
        except Exception as exc:
            raise UserError(_("Failed to remove embeddings from knowledge base: %s") % str(exc))

        document.sudo().unlink()
        return {"success": True}

    @http.route("/kb/api/rebuild-index", type="json", auth="user", methods=["POST"], csrf=False)
    def rebuild_index(self):
        if not request.env.user.has_group("odoo_openai_chat.group_open_ai_admin"):
            raise AccessError(_("Only Knowledge Base Admins can manage documents."))

        try:
            _trigger_ingestion()
            return {"success": True, "message": _("Knowledge base rebuild started.")}
        except Exception as exc:
            return {"success": False, "error": str(exc)}
