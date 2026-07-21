import os
from typing import Any, Dict

SUPPORTED_EXTENSIONS = ['.pdf', '.txt', '.docx', '.csv']
SUPPORTED_MIME_TYPES = {
    '.pdf': {'application/pdf'},
    '.txt': {'text/plain', 'text/csv', 'application/octet-stream'},
    '.docx': {'application/vnd.openxmlformats-officedocument.wordprocessingml.document'},
    '.csv': {'text/csv', 'application/csv', 'application/octet-stream'},
}


def validate_upload_file(file_name: str, mime_type: str | None = None) -> Dict[str, Any]:
    if not file_name:
        raise ValueError('Please select a file to upload.')

    extension = os.path.splitext(file_name)[1].lower()
    if extension not in SUPPORTED_EXTENSIONS:
        raise ValueError(
            f'Unsupported file type: {extension or "(none)"}. Supported types: {", ".join(SUPPORTED_EXTENSIONS)}'
        )

    if mime_type and extension in SUPPORTED_MIME_TYPES:
        if mime_type not in SUPPORTED_MIME_TYPES[extension]:
            raise ValueError(
                f'File type mismatch for {file_name}: expected {extension} content but received {mime_type}.'
            )

    return {
        'file_name': file_name,
        'extension': extension,
        'mime_type': mime_type or 'application/octet-stream',
    }


def build_document_metadata(
    file_name: str,
    mime_type: str | None,
    file_size: int,
    uploaded_by: str,
    description: str | None = None,
) -> Dict[str, Any]:
    validated = validate_upload_file(file_name, mime_type)
    return {
        **validated,
        'file_size': file_size or 0,
        'uploaded_by': uploaded_by or 'Unknown',
        'description': description or '',
    }
