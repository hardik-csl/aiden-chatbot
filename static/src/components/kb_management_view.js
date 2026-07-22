/** @odoo-module **/
import { Component, useState, onWillStart, onMounted } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { sprintf } from "@web/core/utils/strings";

export class KnowledgeBaseManager extends Component {
    static template = "odoo_openai_chat.KnowledgeBaseManager";
    static props = {};

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");

        this.state = useState({
            documents: [],
            loading: false,
            uploading: false,
            uploadProgress: 0,
            searchQuery: "",
            filterStatus: "",
            sortBy: "upload_date",
            sortOrder: "desc",
            confirmingDeleteId: null,
            notifications: [],
            isDragging: false,
            showDropZone: false,
        });

        this.CHUNK_SIZE = 5 * 1024 * 1024;

        onWillStart(async () => {
            await this.loadDocuments();
        });

        onMounted(() => {
            this._setupDragDrop();
        });
    }

    _setupDragDrop() {
        const onDragOver = (ev) => {
            ev.preventDefault();
            ev.stopPropagation();
            this.state.isDragging = true;
        };
        const onDragLeave = (ev) => {
            ev.preventDefault();
            ev.stopPropagation();
            this.state.isDragging = false;
        };
        const onDrop = async (ev) => {
            ev.preventDefault();
            ev.stopPropagation();
            this.state.isDragging = false;
            this.state.showDropZone = false;
            const files = ev.dataTransfer.files;
            if (files.length > 0) {
                await this._uploadFiles(files);
            }
        };

        document.addEventListener("dragover", onDragOver);
        document.addEventListener("dragleave", onDragLeave);
        document.addEventListener("drop", onDrop);
        this._cleanupDragDrop = () => {
            document.removeEventListener("dragover", onDragOver);
            document.removeEventListener("dragleave", onDragLeave);
            document.removeEventListener("drop", onDrop);
        };
    }

    onWillUnmount() {
        if (this._cleanupDragDrop) {
            this._cleanupDragDrop();
        }
    }

    async loadDocuments() {
        this.state.loading = true;
        try {
            const domain = [];
            if (this.state.searchQuery) {
                domain.push(["name", "ilike", this.state.searchQuery]);
            }
            if (this.state.filterStatus) {
                domain.push(["ingestion_status", "=", this.state.filterStatus]);
            }
            const order = `${this.state.sortBy} ${this.state.sortOrder}`;
            this.state.documents = await this.orm.searchRead(
                "ai.knowledge.document",
                domain,
                ["name", "file_name", "upload_date", "uploaded_by", "ingestion_status", "file_size", "mime_type", "id"],
                { order }
            );
        } catch (error) {
            this._notify("Failed to load documents.", "danger");
        } finally {
            this.state.loading = false;
        }
    }

    onSearchInput() {
        clearTimeout(this._searchDebounce);
        this._searchDebounce = setTimeout(() => {
            this.loadDocuments();
        }, 300);
    }

    onFilterChange() {
        this.loadDocuments();
    }

    onSortChange() {
        this.loadDocuments();
    }

    async triggerFilePicker() {
        const input = document.createElement("input");
        input.type = "file";
        input.multiple = true;
        input.accept = ".pdf,.txt,.docx,.csv";
        input.onchange = async () => {
            if (input.files.length > 0) {
                await this._uploadFiles(input.files);
            }
        };
        input.click();
    }

    async _uploadFiles(fileList) {
        this.state.uploading = true;
        this.state.uploadProgress = 0;
        const formData = new FormData();
        const files = Array.from(fileList);

        for (const file of files) {
            formData.append("files[]", file);
        }

        try {
            const xhr = new XMLHttpRequest();
            const uploadPromise = new Promise((resolve, reject) => {
                xhr.upload.addEventListener("progress", (evt) => {
                    if (evt.lengthComputable) {
                        this.state.uploadProgress = Math.round((evt.loaded / evt.total) * 100);
                    }
                });
                xhr.onreadystatechange = () => {
                    if (xhr.readyState === XMLHttpRequest.DONE) {
                        if (xhr.status === 200) {
                            resolve(JSON.parse(xhr.responseText));
                        } else {
                            const errorData = JSON.parse(xhr.responseText).catch(() => ({}));
                            reject(new Error(errorData?.error || "Upload failed"));
                        }
                    }
                };
            });

            xhr.open("POST", "/kb/api/upload", true);
            xhr.send(formData);
            const data = await uploadPromise;

            const results = data.results || [];
            const successes = results.filter(r => r.status === "done").length;
            const failures = results.filter(r => r.status === "failed");

            if (successes > 0) {
                this._notify(
                    sprintf("%s document%s uploaded successfully.", successes, successes > 1 ? "s" : ""),
                    "success"
                );
            }
            if (failures.length > 0) {
                const names = failures.map(f => f.name || "unknown").join(", ");
                this._notify(
                    sprintf("Failed to upload: %s", names),
                    "danger"
                );
            }

            this.state.uploadProgress = 100;
            await this.loadDocuments();
        } catch (error) {
            this._notify(error.message || "Upload failed.", "danger");
        } finally {
            setTimeout(() => {
                this.state.uploading = false;
                this.state.uploadProgress = 0;
            }, 500);
        }
    }

    startDelete(doc) {
        this.state.confirmingDeleteId = doc.id;
    }

    cancelDelete() {
        this.state.confirmingDeleteId = null;
    }

    async confirmDelete(doc) {
        try {
            await this.orm.call("ai.knowledge.document", "action_delete_document", [[doc.id]]);
            this._notify(sprintf("%s deleted successfully.", doc.name), "success");
            this.state.confirmingDeleteId = null;
            await this.loadDocuments();
        } catch (error) {
            this._notify(error.message || "Delete failed.", "danger");
        }
    }

    _notify(message, type = "success") {
        const id = Date.now() + Math.random();
        this.state.notifications = [...this.state.notifications, { id, message, type }];
        setTimeout(() => {
            this.state.notifications = this.state.notifications.filter(n => n.id !== id);
        }, 4000);
    }

    dismissNotification(id) {
        this.state.notifications = this.state.notifications.filter(n => n.id !== id);
    }

    formatSize(bytes) {
        if (!bytes && bytes !== 0) return "-";
        if (bytes < 1024) return bytes + " B";
        if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + " KB";
        return (bytes / (1024 * 1024)).toFixed(1) + " MB";
    }

    formatDate(dateStr) {
        if (!dateStr) return "-";
        const date = new Date(dateStr);
        if (isNaN(date)) return dateStr;
        return date.toLocaleDateString("en-US", {
            year: "numeric",
            month: "short",
            day: "numeric",
            hour: "2-digit",
            minute: "2-digit",
        });
    }

    getStatusBadgeClass(status) {
        switch (status) {
            case "done": return "badge-success";
            case "pending": return "badge-warning";
            case "failed": return "badge-danger";
            default: return "badge-secondary";
        }
    }

    getStatusLabel(status) {
        switch (status) {
            case "done": return "Completed";
            case "pending": return "Pending";
            case "failed": return "Failed";
            default: return status;
        }
    }
}

registry.category("actions").add("action_knowledge_base_manager", KnowledgeBaseManager);
