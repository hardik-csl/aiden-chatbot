import base64
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..knowledge_upload import build_document_metadata, remove_document_file, validate_upload_file


class AIKnowledgeDocument(models.Model):
    _name = 'ai.knowledge.document'
    _description = 'Knowledge Document'
    _order = 'name'

    name = fields.Char(string='Document Name', required=True)
    description = fields.Text(string='Description')
    datas = fields.Binary(string='File', attachment=True)
    file_name = fields.Char(string='File Name')
    stored_file_name = fields.Char(string='Stored File Name')
    mime_type = fields.Char(string='Mime Type')
    file_size = fields.Integer(string='File Size')
    upload_date = fields.Datetime(string='Upload Date', default=lambda self: fields.Datetime.now())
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

        self.stored_file_name = target_name
        target_path.write_bytes(base64.b64decode(payload))
        return str(target_path)

    def _trigger_ingestion(self):
        module_dir = Path(__file__).resolve().parent.parent
        script_path = module_dir / 'mentor_brain' / 'ingest.py'
        if not script_path.exists():
            raise UserError(_('Ingestion script not found.'))

        try:
            completed = subprocess.run(
                [sys.executable, str(script_path)],
                capture_output=True,
                text=True,
                cwd=str(module_dir),
                timeout=600,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise UserError(_('The knowledge base ingestion timed out.')) from exc

        if completed.returncode != 0:
            raise UserError(
                _('Knowledge base ingestion failed. {details}').format(
                    details=completed.stderr.strip() or completed.stdout.strip() or 'Unknown error.'
                )
            )

        return completed.stdout.strip()

    def _rebuild_vector_db(self):
        module_dir = Path(__file__).resolve().parent.parent
        script_path = module_dir / 'mentor_brain' / 'ingest.py'
        if not script_path.exists():
            raise UserError(_('Ingestion script not found.'))

        try:
            completed = subprocess.run(
                [sys.executable, str(script_path)],
                capture_output=True,
                text=True,
                cwd=str(module_dir),
                timeout=600,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise UserError(_('The knowledge base rebuild timed out.')) from exc

        if completed.returncode != 0:
            raise UserError(
                _('The knowledge base rebuild failed. {details}').format(
                    details=completed.stderr.strip() or completed.stdout.strip() or 'Unknown error.'
                )
            )

        return completed.stdout.strip()

    def _delete_document_storage(self):
        module_dir = Path(__file__).resolve().parent.parent
        knowledge_dir = module_dir / 'mentor_brain' / 'knowledge_base'
        knowledge_dir.mkdir(parents=True, exist_ok=True)

        stored_name = self.stored_file_name or self.file_name
        if not stored_name:
            return self._rebuild_vector_db()

        target_path = knowledge_dir / stored_name
        backup_dir = Path(tempfile.mkdtemp(prefix='knowledge-delete-', dir=str(module_dir)))
        backup_path = backup_dir / stored_name

        try:
            if target_path.exists() and target_path.is_file():
                shutil.copy2(target_path, backup_path)
                remove_document_file(stored_name, storage_dir=knowledge_dir)
            self._rebuild_vector_db()
        except Exception:
            if backup_path.exists():
                shutil.copy2(backup_path, target_path)
            raise
        finally:
            shutil.rmtree(backup_dir, ignore_errors=True)

        return True

    def action_ingest_document(self):
        self.ensure_one()
        if not self.env.user.has_group('odoo_openai_chat.group_open_ai_admin'):
            raise UserError(_('Only administrators can trigger ingestion.'))

        try:
            self._trigger_ingestion()
        except Exception as exc:
            self.ingestion_status = 'failed'
            self.ingestion_error = str(exc)
            self.ingested = False
            raise

        self.ingestion_status = 'done'
        self.ingestion_error = False
        self.ingested = True
        return True

    def action_delete_document(self):
        self.ensure_one()
        if not self.env.user.has_group('odoo_openai_chat.group_open_ai_admin'):
            raise UserError(_('Only administrators can delete knowledge documents.'))

        try:
            self._delete_document_storage()
            self.unlink()
        except Exception as exc:
            raise UserError(_('Could not delete the document: {error}').format(error=str(exc))) from exc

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
        if not self.env.user.has_group('odoo_openai_chat.group_open_ai_admin'):
            raise UserError(_('Only administrators can upload knowledge documents.'))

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
                metadata = build_document_metadata(
                    file_name=attachment.name,
                    mime_type=attachment.mimetype,
                    file_size=attachment.file_size or 0,
                    uploaded_by=self.env.user.name,
                    description='',
                )
                document = document_model.create({
                    'name': attachment.name,
                    'description': metadata['description'],
                    'file_name': metadata['file_name'],
                    'datas': attachment.datas,
                    'mime_type': metadata['mime_type'],
                    'file_size': metadata['file_size'],
                    'upload_date': fields.Datetime.now(),
                    'uploaded_by': self.env.user.id,
                    'ingestion_status': 'pending',
                    'ingested': False,
                })
                document._materialize_uploaded_file(attachment.datas, attachment.name)
                successful_documents.append(document)
            except Exception as exc:
                failures.append(f'{attachment.name}: {exc}')

        # Queue ingestion as an asynchronous job to avoid heavy work inside the web request
        if successful_documents:
            try:
                # mark documents as pending and create an ingest job
                for document in successful_documents:
                    document.ingestion_status = 'pending'
                    document.ingestion_error = False

                job = self.env['ai.knowledge.ingest.job'].create({
                    'name': 'Ingest Job - %s' % fields.Datetime.now(),
                    'document_ids': [(6, 0, [d.id for d in successful_documents])],
                    'state': 'queued',
                })

            except Exception as exc:
                failures.append(str(exc))

        self.progress = 100
        self.state = 'done'
        self.status_message = _('Upload complete') if not failures else _('Upload completed with warnings')
        self.env.cr.commit()

        if failures:
            raise UserError(_('Upload finished but some files could not be processed:\n- {errors}').format(
                errors='\n- '.join(failures)
            ))

        return {'type': 'ir.actions.act_window_close'}


class AIKnowledgeIngestJob(models.Model):
    _name = 'ai.knowledge.ingest.job'
    _description = 'Knowledge Base Ingest Job'

    name = fields.Char(string='Job Name', required=True)
    document_ids = fields.Many2many('ai.knowledge.document', string='Documents')
    state = fields.Selection([
        ('queued', 'Queued'),
        ('running', 'Running'),
        ('done', 'Done'),
        ('failed', 'Failed'),
    ], string='State', default='queued')
    result_text = fields.Text(string='Result')

    def action_run_job(self):
        self.ensure_one()
        if self.state == 'running':
            return True
        self.state = 'running'
        self._cr.commit()

        module_dir = Path(__file__).resolve().parent.parent
        script_path = module_dir / 'mentor_brain' / 'ingest.py'
        if not script_path.exists():
            self.state = 'failed'
            self.result_text = 'Ingest script missing.'
            return False

        try:
            completed = subprocess.run(
                [sys.executable, str(script_path)],
                capture_output=True,
                text=True,
                cwd=str(module_dir),
                timeout=1800,
                check=False,
            )
        except Exception as exc:
            self.state = 'failed'
            self.result_text = str(exc)
            for doc in self.document_ids:
                doc.ingestion_status = 'failed'
                doc.ingestion_error = str(exc)
            return False

        if completed.returncode != 0:
            self.state = 'failed'
            self.result_text = completed.stderr or completed.stdout or 'Unknown error'
            for doc in self.document_ids:
                doc.ingestion_status = 'failed'
                doc.ingestion_error = self.result_text
            return False

        # success
        self.state = 'done'
        self.result_text = completed.stdout.strip()
        for doc in self.document_ids:
            doc.ingestion_status = 'done'
            doc.ingested = True
            doc.ingestion_error = False

        return True