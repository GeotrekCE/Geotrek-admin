(function () {
    if (window._accessibilityAttachmentInitialized) {
        return;
    }
    window._accessibilityAttachmentInitialized = true;

    var modalEl = document.getElementById('attachment-accessibility-form-modal');
    var formWrapper = document.querySelector('.file-attachment-accessibility-form');

    function isBootstrap5Modal() {
        return Boolean(
            window.bootstrap &&
            window.bootstrap.Modal &&
            typeof window.bootstrap.Modal.getOrCreateInstance === 'function'
        );
    }

    function showModal(el) {
        if (!el) {
            return;
        }
        if (isBootstrap5Modal()) {
            window.bootstrap.Modal.getOrCreateInstance(el).show();
        } else if (window.jQuery && window.jQuery.fn && window.jQuery.fn.modal) {
            window.jQuery(el).modal('show');
        }
    }

    function hideModal(el) {
        if (!el) {
            return;
        }
        if (isBootstrap5Modal()) {
            window.bootstrap.Modal.getOrCreateInstance(el).hide();
        } else if (window.jQuery && window.jQuery.fn && window.jQuery.fn.modal) {
            window.jQuery(el).modal('hide');
        }
    }

    function hideDropdown(triggerEl) {
        var group = triggerEl.closest('.btn-group, .dropdown');
        if (!group) {
            return;
        }
        var toggle = group.querySelector('[data-toggle="dropdown"], [data-bs-toggle="dropdown"]');
        if (!toggle) {
            return;
        }
        if (
            window.bootstrap &&
            window.bootstrap.Dropdown &&
            typeof window.bootstrap.Dropdown.getInstance === 'function'
        ) {
            var dropdown = window.bootstrap.Dropdown.getInstance(toggle);
            if (dropdown) {
                dropdown.hide();
            }
        } else if (window.jQuery && window.jQuery.fn && window.jQuery.fn.dropdown) {
            window.jQuery(toggle).dropdown('hide');
        }
    }

    function openConfirmModal(el, options) {
        if (typeof window.paperclipConfirmModal === 'function') {
            window.paperclipConfirmModal(el, options);
        } else if (window.jQuery && window.jQuery.fn && window.jQuery.fn.confirmModal) {
            window.jQuery(el).confirmModal(options);
        } else if (window.confirm(options.body) && typeof options.callback === 'function') {
            options.callback();
        }
    }

    function watchFileInput(container) {
        if (!container) {
            return;
        }
        var form = container.querySelector('form.attachments-accessibility');
        if (!form) {
            return;
        }
        var fileInput = form.querySelector('input[type="file"]');
        if (!fileInput || fileInput.dataset.accessibilityWatched) {
            return;
        }
        fileInput.dataset.accessibilityWatched = 'true';

        fileInput.addEventListener('change', function (e) {
            var chosenFiles = e.currentTarget.files;
            if (!chosenFiles || chosenFiles.length === 0) {
                return;
            }
            var filename = chosenFiles[0].name;

            var nextEl = fileInput.nextElementSibling;
            if (nextEl && nextEl.classList.contains('custom-file-label')) {
                nextEl.textContent = filename;
            }

            var titleInput = form.querySelector('input[name="title"]');
            if (titleInput && !titleInput.readOnly) {
                titleInput.value = filename.replace(/\.[^/.]+$/, '');
            }
        });
    }

    function resetAccessibilityModal() {
        if (!modalEl || !formWrapper) {
            return;
        }
        var titleEl = modalEl.querySelector('.modal-title');
        if (titleEl && titleEl.dataset.addTitle) {
            titleEl.textContent = titleEl.dataset.addTitle;
        }
        var updateEl = formWrapper.querySelector('.update');
        var loadingEl = formWrapper.querySelector('.loading');
        var createEl = formWrapper.querySelector('.create');
        if (updateEl) {
            updateEl.innerHTML = '';
            updateEl.classList.add('d-none');
        }
        if (loadingEl) {
            loadingEl.classList.add('d-none');
        }
        if (createEl) {
            createEl.classList.remove('d-none');
            createEl.style.display = '';
        }
    }

    if (modalEl) {
        modalEl.addEventListener('hidden.bs.modal', resetAccessibilityModal);
        if (!isBootstrap5Modal() && window.jQuery) {
            window.jQuery(modalEl).on('hidden.bs.modal', resetAccessibilityModal);
        }
    }

    //
    // Add accessibility attachment
    //
    document.addEventListener('click', function (e) {
        if (!e.target.closest('.add-accessibility-action')) {
            return;
        }
        resetAccessibilityModal();
        if (formWrapper) {
            watchFileInput(formWrapper.querySelector('.create'));
        }
    });

    //
    // Update accessibility attachment
    //
    document.addEventListener('click', function (e) {
        var trigger = e.target.closest('.update-accessibility-action');
        if (!trigger) {
            return;
        }
        e.preventDefault();

        hideDropdown(trigger);
        var updateUrl = trigger.dataset.updateUrl;
        var row = trigger.closest('tr');
        var fileTitle = row && row.dataset.title ? row.dataset.title : '';

        if (!modalEl || !formWrapper) {
            return;
        }

        var titleEl = modalEl.querySelector('.modal-title');
        var createEl = formWrapper.querySelector('.create');
        var updateEl = formWrapper.querySelector('.update');
        var loadingEl = formWrapper.querySelector('.loading');

        if (titleEl) {
            titleEl.textContent =
                (titleEl.dataset.updateTitle || '') + (fileTitle ? ' ' + fileTitle : '');
        }
        if (createEl) {
            createEl.classList.add('d-none');
        }
        if (updateEl) {
            updateEl.innerHTML = '';
            updateEl.classList.add('d-none');
        }
        if (loadingEl) {
            loadingEl.classList.remove('d-none');
        }
        showModal(modalEl);

        fetch(updateUrl, { credentials: 'same-origin' })
            .then(function (response) {
                if (!response.ok) {
                    throw new Error('HTTP ' + response.status);
                }
                return response.text();
            })
            .then(function (html) {
                if (loadingEl) {
                    loadingEl.classList.add('d-none');
                }
                if (updateEl) {
                    updateEl.innerHTML = html;
                    updateEl.classList.remove('d-none');
                    watchFileInput(updateEl);
                    var cancelBtn = updateEl.querySelector('#button-id-cancel');
                    if (cancelBtn) {
                        cancelBtn.addEventListener('click', function () {
                            hideModal(modalEl);
                        });
                    }
                }
            })
            .catch(function () {
                if (loadingEl) {
                    loadingEl.classList.add('d-none');
                }
            });
    });

    //
    // Delete single accessibility attachment with confirm modal
    //
    document.addEventListener('click', function (e) {
        var trigger = e.target.closest('.delete-accessibility-action');
        if (!trigger) {
            return;
        }
        e.preventDefault();

        hideDropdown(trigger);
        var deleteUrl = trigger.dataset.deleteUrl;
        var confirmModalEl = document.querySelector('.confirm-modal-accessibility');
        var row = trigger.closest('tr');
        var title = row && row.dataset.title ? row.dataset.title : '';

        openConfirmModal(confirmModalEl, {
            heading: confirmModalEl.dataset.confirmDeleteHeading,
            body: confirmModalEl.dataset.confirmDeleteMsg.replace('{file}', title),
            closeBtnText: confirmModalEl.dataset.confirmDeleteCloseButton,
            confirmBtnText: confirmModalEl.dataset.confirmDeleteConfirmButton,
            confirmBtnClass: 'btn-danger',
            callback: function () {
                window.location = deleteUrl;
            }
        });
    });

    if (formWrapper) {
        watchFileInput(formWrapper.querySelector('.create'));
    }
})();
