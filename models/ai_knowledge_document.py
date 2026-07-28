import base64
import json
import logging
import os
import psutil
import re
import subprocess
import sys
from pathlib import Path

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..knowledge_upload import build_document_metadata, validate_upload_file

_WARNING_RE = re.compile(r"^(.*Warning:.*)$", re.MULTILINE)
_REQUIRED_IMPORTS = ("langchain_core", "pypdf", "sentence_transformers")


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


class AIKnowledgeDocument(models.Model):
    _name = 'ai.knowledge.document'
    _description = 'Knowledge Document'
    _order = 'name'

    name = fields.Char(string='Document Name', required=True)
    description = fields.Text(string='Description')
    datas = fields.Binary(string='File', attachment=True)
    file_name = fields.Char(string='File Name')
    mime_type = fields.Char(string='Mime Type')
    file_size = fields.Integer(string='File Size')
    upload_date = fields.Datetime(string='Upload Date', default=fields.Datetime.now)
    uploaded_by = fields.Many2one('res.users', string='Uploaded By', default=lambda self: self.env.user)
    active = fields.Boolean(string='Active', default=True)
    ingestion_status = fields.Selection([
        ('pending', 'Pending'),
        ('done', 'Completed'),
        ('failed', 'Failed'),
    ], string='Ingestion Status', default='pending')
    ingestion_error = fields.Text(string='Ingestion Error')
    ingested = fields.Boolean(string='Ingested', default=False)

    def _materialize_uploaded_file(self, payload, original_name):
        module_dir = Path(__file__).resolve().parent.parent
        knowledge_dir = module_dir / 'mentor_brain' / 'knowledge_base'
        knowledge_dir.mkdir(parents=True, exist_ok=True)

        validated = validate_upload_file(original_name, self.mime_type or None)
        extension = validated['extension']
        target_name = original_name
        target_path = knowledge_dir / target_name
        counter = 1
        while target_path.exists():
            stem = Path(original_name).stem
            suffix = Path(original_name).suffix
            target_name = f'{stem}-{counter}{suffix}'
            target_path = knowledge_dir / target_name
            counter += 1

        self.file_name = target_name
        
        # Decode and validate payload before writing
        decoded_data = base64.b64decode(payload)
        if not decoded_data or len(decoded_data) == 0:
            raise ValueError(_("Uploaded file data is empty."))
        
        target_path.write_bytes(decoded_data)
        return str(target_path)

    def _trigger_ingestion(self, *, async_mode: bool = False):
        """Trigger ingestion for this specific document only."""
        module_dir = Path(__file__).resolve().parent.parent
        script_path = module_dir / 'mentor_brain' / 'ingest.py'
        if not script_path.exists():
            raise UserError(_('Ingestion script not found.'))

        knowledge_dir = module_dir / 'mentor_brain' / 'knowledge_base'
        knowledge_dir.mkdir(parents=True, exist_ok=True)

        python = _find_suitable_python()
        cmd = [python, str(script_path), '--file', self.file_name]

        if async_mode:
            try:
                subprocess.Popen(
                    cmd,
                    cwd=str(module_dir),
                    start_new_session=True,
                    close_fds=True,
                )
            except Exception as exc:
                raise UserError(_('Failed to start ingestion: %s') % str(exc)) from exc
            return True

        try:
            completed = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                cwd=str(module_dir),
                timeout=300,  # 5 minutes for single file
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise UserError(_('The knowledge base ingestion timed out.')) from exc

        if completed.returncode != 0:
            details = completed.stderr.strip() or completed.stdout.strip() or 'Unknown error.'
            details = _WARNING_RE.sub('', details).strip()
            if 'Traceback (most recent call last):' in details:
                traceback_tail = details.split('Traceback (most recent call last):', 1)[-1].strip()
                last_line = traceback_tail.splitlines()[-1].strip() if traceback_tail else details
                details = last_line or details
            raise UserError(
                _('Knowledge base ingestion failed. {details}').format(
                    details=details
                )
            )

        return completed.stdout.strip()

    def action_ingest_document(self):
        self.ensure_one()
        try:
            self._trigger_ingestion(async_mode=True)
            self.ingestion_status = 'pending'
            self.ingestion_error = False
            self.ingested = False
        except Exception as exc:
            self.ingestion_status = 'failed'
            self.ingestion_error = str(exc)
            self.ingested = False
            raise
        return True

    def action_rebuild_knowledge_base(self):
        self.ensure_one()
        module_dir = Path(__file__).resolve().parent.parent
        script_path = module_dir / 'mentor_brain' / 'ingest.py'
        if not script_path.exists():
            raise UserError(_('Ingestion script not found.'))

        python = _find_suitable_python()
        try:
            subprocess.Popen(
                [python, str(script_path)],
                cwd=str(module_dir),
                start_new_session=True,
                close_fds=True,
            )
        except Exception as exc:
            raise UserError(_('Failed to start knowledge base rebuild: %s') % str(exc)) from exc

        return True

    def action_delete_document(self):
        self.ensure_one()
        file_name = self.file_name
        module_dir = Path(__file__).resolve().parent.parent
        kb_base = module_dir / 'mentor_brain' / 'knowledge_base'

        kb_path = kb_base / file_name
        try:
            if kb_path.exists():
                kb_path.unlink()
        except Exception as exc:
            raise UserError(_('Failed to delete physical file: %s') % str(exc))

        relative_path = None
        for root, _dirs, files in os.walk(kb_base):
            if file_name in files:
                relative_path = os.path.relpath(os.path.join(root, file_name), module_dir)
                break

        db_path = module_dir / 'mentor_brain' / 'chroma_db' / 'index.json'
        try:
            if db_path.exists():
                with db_path.open('r', encoding='utf-8') as handle:
                    records = json.load(handle)
                records = [
                    record for record in records
                    if record.get('metadata', {}).get('source') != file_name
                    and record.get('metadata', {}).get('relative_path') not in (
                        None, file_name, f'knowledge_base/{file_name}', relative_path
                    )
                ]
                with db_path.open('w', encoding='utf-8') as handle:
                    json.dump(records, handle, ensure_ascii=False)
        except Exception as exc:
            raise UserError(_('Failed to remove embeddings from knowledge base: %s') % str(exc))

        self.sudo().unlink()

    def action_open_delete_wizard(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Confirm Delete'),
            'res_model': 'ai.knowledge.delete.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_document_id': self.id},
        }

    @api.model
    def _cron_process_pending_ingestion(self):
        """Process pending documents using subprocess to avoid memory issues in cron thread."""
        logger = logging.getLogger(__name__)
        
        # Check available memory before processing
        available_memory = psutil.virtual_memory().available
        
        # Skip if memory is low (less than 800MB available)
        if available_memory < 800 * 1024 * 1024:  # 800MB
            logger.warning("Skipping ingestion due to low memory: %d MB available", available_memory // (1024 * 1024))
            return
        
        # Process only one document per run to minimize memory impact
        pending_docs = self.search([
            ('ingestion_status', '=', 'pending'),
            ('ingested', '=', False)
        ], limit=1)  # Process only 1 document per run
        
        if not pending_docs:
            return
        
        doc = pending_docs[0]
        try:
            # Mark as processing to avoid duplicate processing
            doc.write({'ingestion_status': 'pending'})  # Keep pending but process
            self.env.cr.commit()
            
            # Use subprocess to run ingestion outside of Odoo memory space
            module_dir = Path(__file__).resolve().parent.parent
            script_path = module_dir / 'mentor_brain' / 'ingest.py'
            python = _find_suitable_python()
            
            # Run ingestion as subprocess with timeout
            completed = subprocess.run(
                [python, str(script_path), '--file', doc.file_name],
                capture_output=True,
                text=True,
                cwd=str(module_dir),
                timeout=600,  # 10 minutes timeout
                check=False,
            )
            
            if completed.returncode == 0:
                doc.write({
                    'ingestion_status': 'done',
                    'ingestion_error': False,
                    'ingested': True,
                })
                logger.info("Successfully ingested document: %s", doc.name)
            else:
                error_details = completed.stderr.strip() or completed.stdout.strip() or 'Unknown error'
                error_details = _WARNING_RE.sub('', error_details).strip()
                if 'Traceback (most recent call last):' in error_details:
                    traceback_tail = error_details.split('Traceback (most recent call last):', 1)[-1].strip()
                    last_line = traceback_tail.splitlines()[-1].strip() if traceback_tail else error_details
                    error_details = last_line or error_details
                
                doc.write({
                    'ingestion_status': 'failed',
                    'ingestion_error': error_details,
                    'ingested': False,
                })
                logger.error("Failed to ingest document %s: %s", doc.name, error_details)
            
            self.env.cr.commit()
            
        except subprocess.TimeoutExpired as exc:
            doc.write({
                'ingestion_status': 'failed',
                'ingestion_error': 'Ingestion timed out',
                'ingested': False,
            })
            self.env.cr.commit()
            logger.error("Ingestion timed out for document %s", doc.name)
            
        except Exception as exc:
            logger.error("Failed to process document %s: %s", doc.name, str(exc))
            self.env.cr.rollback()


class AIKnowledgeDeleteWizard(models.TransientModel):
    _name = 'ai.knowledge.delete.wizard'
    _description = 'Knowledge Document Delete Confirmation Wizard'

    document_id = fields.Many2one(
        'ai.knowledge.document',
        string='Document',
        required=True,
        ondelete='cascade',
    )
    file_name = fields.Char(
        string='File Name',
        related='document_id.file_name',
        readonly=True,
    )
    confirmation = fields.Text(
        string='Warning',
        default=lambda self: _(
            'This will permanently delete the document record, remove the physical file, '
            'and purge its embeddings from the knowledge base. This action cannot be undone.'
        ),
        readonly=True,
    )

    def action_confirm_delete(self):
        self.ensure_one()
        self.document_id.sudo().action_delete_document()
        return {'type': 'ir.actions.act_window_close'}


class AIKnowledgeUploadWizard(models.TransientModel):
    _name = 'ai.knowledge.upload.wizard'
    _description = 'Knowledge Base Upload Wizard'

    attachment_ids = fields.Many2many(
        'ir.attachment',
        string='Files',
        required=True,
    )
    progress = fields.Integer(string='Upload Progress', default=0)
    status_message = fields.Char(string='Status', default='Ready to upload')
    state = fields.Selection([
        ('draft', 'Draft'),
        ('uploading', 'Uploading'),
        ('done', 'Done'),
    ], string='State', default='draft')

    @api.model
    def default_get(self, fields_list):
        defaults = super().default_get(fields_list)
        defaults.update({
            'progress': 0,
            'status_message': 'Ready to upload',
            'state': 'draft',
        })
        return defaults

    def action_upload_documents(self):
        if not self.attachment_ids:
            raise UserError(_('Please select at least one document to upload.'))

        document_model = self.env['ai.knowledge.document']
        successful_documents = []
        failures = []
        total_files = len(self.attachment_ids)

        self.state = 'uploading'
        self.progress = 0
        self.status_message = _('Preparing upload...')
        self.env.cr.commit()

        for index, attachment in enumerate(self.attachment_ids, start=1):
            self.progress = int((index / total_files) * 100)
            self.status_message = _('Uploading {name} ({index}/{total})').format(
                name=attachment.name,
                index=index,
                total=total_files,
            )
            self.env.cr.commit()

            try:
                validate_upload_file(attachment.name, attachment.mimetype)
                metadata = build_document_metadata(
                    file_name=attachment.name,
                    mime_type=attachment.mimetype,
                    file_size=attachment.file_size or 0,
                    uploaded_by=self.env.user.name,
                    description='',
                )

                module_dir = Path(__file__).resolve().parent.parent
                knowledge_dir = module_dir / 'mentor_brain' / 'knowledge_base'
                knowledge_dir.mkdir(parents=True, exist_ok=True)

                target_name = metadata['file_name']
                target_path = knowledge_dir / target_name
                counter = 1
                while target_path.exists():
                    stem = Path(metadata['file_name']).stem
                    suffix = Path(metadata['file_name']).suffix
                    target_name = f'{stem}-{counter}{suffix}'
                    target_path = knowledge_dir / target_name
                    counter += 1

                if attachment.store_fname:
                    source_path = attachment._full_path(attachment.store_fname)
                    with open(source_path, 'rb') as src, open(target_path, 'wb') as dst:
                        shutil.copyfileobj(src, dst, length=1024 * 1024)
                else:
                    data = base64.b64decode(attachment.datas or '')
                    if not data:
                        raise ValueError(_("Uploaded file data is empty."))
                    target_path.write_bytes(data)

                actual_size = target_path.stat().st_size
                if actual_size == 0:
                    raise UserError(_("Uploaded file is empty."))
                logger.info("KB wizard file saved: name=%s size=%s path=%s", target_name, actual_size, target_path)

                document = document_model.create({
                    'name': target_name,
                    'description': metadata['description'],
                    'file_name': target_name,
                    'datas': False,
                    'mime_type': metadata['mime_type'],
                    'file_size': actual_size,
                    'upload_date': fields.Datetime.now(),
                    'uploaded_by': self.env.user.id,
                    'ingestion_status': 'pending',
                    'ingested': False,
                })
                logger.info("KB wizard document created: doc_id=%s name=%s", document.id, document.file_name)

                try:
                    available_memory = psutil.virtual_memory().available
                    if available_memory < 1.2 * 1024 * 1024 * 1024:
                        logger.warning("KB wizard ingestion deferred: low memory (%d MB available) for doc_id=%s name=%s", available_memory // (1024 * 1024), document.id, document.file_name)
                    else:
                        document._trigger_ingestion(async_mode=True)
                        logger.info("KB wizard ingestion started (async): doc_id=%s name=%s", document.id, document.file_name)
                    successful_documents.append(document)
                except Exception as ingestion_exc:
                    document.ingestion_status = 'failed'
                    document.ingestion_error = str(ingestion_exc)
                    document.ingested = False
                    logger.error("KB wizard ingestion start failed: doc_id=%s name=%s error=%s", document.id, document.file_name, str(ingestion_exc))
                    failures.append(f'{attachment.name}: {ingestion_exc}')
            except Exception as exc:
                logger.error("KB wizard upload failed: attachment=%s error=%s", attachment.name, str(exc))
                failures.append(f'{attachment.name}: {exc}')

        self.progress = 100
        self.state = 'done'
        self.status_message = _('Upload complete') if not failures else _('Upload completed with warnings')
        self.env.cr.commit()

        if failures:
            raise UserError(_('Upload finished but some files could not be processed:\n- {errors}').format(
                errors='\n- '.join(failures)
            ))

        return {'type': 'ir.actions.act_window_close'}
