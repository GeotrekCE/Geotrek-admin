function getImportStatusConfig(status, labels) {
	switch (status) {
		case 'SUCCESS':
			return {
				state: 'success',
				label: labels.success,
				badgeClass: 'badge-success',
				barClass: 'bg-success',
				animated: false,
				iconHtml: '<i class="bi bi-check-circle-fill text-success"></i>',
			};
		case 'FAILURE':
			return {
				state: 'failure',
				label: labels.failure,
				badgeClass: 'badge-danger',
				barClass: 'bg-danger',
				animated: false,
				iconHtml: '<i class="bi bi-x-circle-fill text-danger"></i>',
			};
		case 'PENDING':
			return {
				state: 'pending',
				label: labels.pending,
				badgeClass: 'badge-secondary',
				barClass: 'bg-secondary',
				animated: true,
				iconHtml: '<i class="bi bi-hourglass-split text-secondary"></i>',
			};
		default:
			return {
				state: 'progress',
				label: labels.progress,
				badgeClass: 'badge-primary',
				barClass: 'bg-primary',
				animated: true,
				iconHtml: '<span class="spinner-border spinner-border-sm text-primary" role="status"></span>',
			};
	}
}

function updateImportProgressBars() {
	const parent = document.querySelector('#progress-bars');
	if (!parent) {
		return;
	}

	const url = parent.dataset.url || '/commands/import-update.json';
	const section = document.querySelector('#progress-section');
	const countBadge = document.querySelector('#progress-count');
	const template = document.querySelector('#import-template');

	const labels = {
		pending: parent.dataset.labelPending || 'Pending',
		progress: parent.dataset.labelProgress || 'In progress',
		success: parent.dataset.labelSuccess || 'Completed',
		failure: parent.dataset.labelFailure || 'Failed',
	};

	$.getJSON(url, function(json) {
		if (!Array.isArray(json)) {
			return;
		}

		if (section) {
			section.classList.toggle('d-none', json.length === 0);
		}
		if (countBadge) {
			countBadge.textContent = String(json.length);
		}

		json.forEach(function(row) {
			const result = row.result || {};
			const config = getImportStatusConfig(row.status, labels);
			let percent = Number(result.current || 0);

			if (row.status === 'SUCCESS' || row.status === 'FAILURE') {
				percent = 100;
			} else if (Number.isNaN(percent)) {
				percent = 0;
			}
			percent = Math.max(0, Math.min(100, Math.round(percent)));

			let element = document.getElementById(row.id);
			if (!element) {
				element = document.createElement('div');
				element.id = row.id;
				element.innerHTML = template.innerHTML;
				parent.appendChild(element);
			}

			const card = element.querySelector('.import-task-card');
			const parserEl = element.querySelector('.parser');
			const filenameEl = element.querySelector('.filename');
			const statusIconEl = element.querySelector('.import-status-icon');
			const statusBadgeEl = element.querySelector('.import-status-badge');
			const percentEl = element.querySelector('.import-percent');
			const progressBar = element.querySelector('.progress-bar');

			if (result.parser) {
				parserEl.textContent = result.parser;
			}
			if (result.filename) {
				filenameEl.textContent = result.filename;
			}

			if (card.dataset.state !== config.state) {
				card.dataset.state = config.state;
				card.classList.remove(
					'import-state-pending',
					'import-state-progress',
					'import-state-success',
					'import-state-failure'
				);
				card.classList.add('import-state-' + config.state);

				statusIconEl.innerHTML = config.iconHtml;
				statusBadgeEl.className = 'import-status-badge badge mr-2 ' + config.badgeClass;
				statusBadgeEl.textContent = config.label;
			}

			progressBar.style.width = percent + '%';
			progressBar.setAttribute('aria-valuenow', String(percent));
			progressBar.classList.remove('bg-primary', 'bg-secondary', 'bg-success', 'bg-danger');
			progressBar.classList.add(config.barClass);
			if (config.animated) {
				progressBar.classList.add('progress-bar-striped', 'progress-bar-animated');
			} else {
				progressBar.classList.remove('progress-bar-striped', 'progress-bar-animated');
			}

			percentEl.textContent = percent + '%';

			if (result.report && !element.dataset.reportRendered) {
				const reportContainer = element.querySelector('.import-task-report');
				reportContainer.innerHTML = result.report;
				reportContainer.style.display = 'block';
				element.dataset.reportRendered = 'true';
			}

			if (result.exc_message && !element.dataset.errorRendered) {
				const errorContainer = element.querySelector('.import-task-error');
				const messageEl = errorContainer.querySelector('.message');
				const errorText = result.exc_type
					? result.exc_type + ' : ' + result.exc_message
					: result.exc_message;
				messageEl.textContent = errorText;
				errorContainer.style.display = 'block';
				element.dataset.errorRendered = 'true';
			}
		});
	});
}

$(document).ready(function() {
	updateImportProgressBars();
	setInterval(updateImportProgressBars, 1000);
});
