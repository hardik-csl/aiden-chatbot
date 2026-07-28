/** @odoo-module **/
import { Component, useState, onWillStart, onMounted, onWillUnmount } from "@odoo/owl";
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
            // Auto-refresh every 10 seconds to check for status updates
            this.refreshInterval = setInterval(() => {
                if (this.state.documents.some(doc => doc.ingestion_status === 'pending')) {
                    this.loadDocuments();
                }
            }, 10000);
        });

        onWillUnmount(() => {
            if (this.refreshInterval) {
                clearInterval(this.refreshInterval);
            }
            if (this._cleanupDragDrop) {
                this._cleanupDragDrop();
            }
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
                        console.log("[UPLOAD] readyState=DONE", xhr.status, xhr.statusText, xhr.responseType, xhr.responseURL);
                        const contentType = xhr.getResponseHeader("Content-Type") || "";
                        console.log("[UPLOAD] Content-Type:", contentType);
                        console.log("[UPLOAD] Response text:", xhr.responseText);
                        const isJson = contentType.includes("application/json");
                        let payload = null;
                        if (isJson) {
                            try {
                                payload = JSON.parse(xhr.responseText);
                            } catch (error) {
                                console.error("UPLOAD JSON PARSE ERROR", error, "Response text:", xhr.responseText);
                                reject(new Error("Invalid server response. Check console for details."));
                                return;
                            }
                        }
                        if (xhr.status === 200 && payload) {
                            resolve(payload);
                        } else {
                            const message = payload?.error || (isJson ? "Upload failed" : `Server returned ${xhr.status} (${contentType})`);
                            reject(new Error(message));
                        }
                    }
                };
                xhr.onerror = () => {
                    console.error("[UPLOAD] XHR network error", xhr.status, xhr.statusText);
                    reject(new Error("Network error during upload. Check console for details."));
                };
                xhr.onabort = () => {
                    console.error("[UPLOAD] XHR aborted");
                    reject(new Error("Upload was aborted."));
                };
            });

            xhr.open("POST", "/kb/api/upload", true);
            xhr.send(formData);
            const data = await uploadPromise;

            const results = data.results || [];
            const successes = results.filter(r => r.status === "done").length;
            const pending = results.filter(r => r.status === "pending").length;
            const failures = results.filter(r => r.status === "failed");

            if (successes > 0 && failures.length === 0) {
                this._notify(
                    sprintf("%s document%s uploaded and ingested successfully.", successes, successes > 1 ? "s" : ""),
                    "success"
                );
            } else if (pending > 0) {
                this._notify(
                    sprintf("%s document%s uploaded. Processing in background - check status shortly.", pending, pending > 1 ? "s" : ""),
                    "info"
                );
            } else if (successes > 0 && failures.length > 0) {
                this._notify(
                    sprintf("%s document%s uploaded successfully, %s failed.", successes, successes > 1 ? "s" : "", failures.length),
                    "warning"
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
