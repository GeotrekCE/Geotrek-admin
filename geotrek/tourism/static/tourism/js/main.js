$(window).on('entity:view:filter', function (e, data) {

    // Date picker
    $('#id_before, #id_after').datepicker({
        autoclose: true,
        language: window.SETTINGS.languages.default,
        format: window.SETTINGS.date_format
    });
    // prevent click on datepicker to close the filter popover
    $(document).on('click', '.datepicker, span.month, th.next, th.prev, th.datepicker-switch, span.year, td.day', function (e) {
        e.stopPropagation();
    });

    var $addButton = $("#list-panel .btn-toolbar .btn.btn-success").first();
    var addUrl = $addButton.attr('href');
});

$(window).on('entity:view:add entity:view:update', function (e, data) {
    var context = data || (e.originalEvent && e.originalEvent.detail) || e.detail;
    // Date picker
    $('#id_begin_date, #id_end_date').datepicker({
        autoclose: true,
        language: window.SETTINGS.languages.default,
        format: window.SETTINGS.date_format
    });

    if(context && context.modelname == 'touristicevent') {
        $('#div_id_cancellation_reason').prop("hidden", !$('#id_cancelled').is(":checked"));
        $('#id_cancelled').change(function () {
            $('#div_id_cancellation_reason').prop("hidden", !this.checked);
        })
        $('#booking_widget').prop("hidden", !$('#id_bookable').is(":checked"));
        $('#id_bookable').change(function () {
            $('#booking_widget').prop("hidden", !this.checked);
        })
    }

    if (!context || context.modelname != 'touristiccontent')
        return;

    // Refresh types by category
    $('#id_category').change(function() {
        update_touristiccontent_types('1');
        update_touristiccontent_types('2');

        // Hide geometry controls depending on category
        var categories = JSON.parse($('#categories-types').text());
        var category = $(this).val();
        var geometry_type = category ? categories[category]['geometry_type'] : 'any';
        if (geometry_type == 'any') {
            $('.leaflet-draw-toolbar a').show();
        }
        else {
            $('.leaflet-draw-toolbar-top a').hide();
            var controls = {'point': 'marker', 'line': 'polyline', 'polygon': 'polygon'};
            $('.leaflet-draw-toolbar a.leaflet-draw-draw-' + controls[geometry_type]).show();
        }
    });
    $('#id_category').trigger('change');
});

function update_touristiccontent_types(n) {
    var categories = JSON.parse($('#categories-types').text());
    var category = $('#id_category').val();
    var $select = $('#id_type' + n);
    var selected = $select.val() || [];

    var types_values = category ? categories[category]['type' + n + '_values'] : {};
    var type_label = category ? categories[category]['type' + n + '_label'] : '';

    // Refresh type label
    $('label[for=id_type' + n + ']').text(type_label);

    // Hide type field if no values for this category
    $('#div_id_type' + n).toggle(Object.keys(types_values).length > 0);

    // Refresh options list for types, depending on category
    $select.empty();
    for(var type_id in types_values) {
        var type_name = types_values[type_id];
        $('<option/>')
            .text(type_name)
            .attr('value', type_id)
            .prop('selected', selected.indexOf(type_id) >= 0)
            .appendTo($select);
    }
    $select.trigger('chosen:updated');
}

(function () {
    function initTouristicEventPlaceAutoLocate() {
        const placeSelect = document.getElementById('id_place');
        const placesCoordsEl = document.getElementById('places-coords');
        if (!placeSelect || !placesCoordsEl) {
            return;
        }

        // Capture MaplibreGeometryField instances on the map so place selection
        // stays synchronized with Geoman features, gmEvents ownership, and the form field store.
        if (
            typeof MaplibreGeometryField !== 'undefined' &&
            !MaplibreGeometryField.prototype._geotrekFieldRegistryPatched
        ) {
            MaplibreGeometryField.prototype._geotrekFieldRegistryPatched = true;
            const origSetupGeomanEvents = MaplibreGeometryField.prototype._setupGeomanEvents;
            MaplibreGeometryField.prototype._setupGeomanEvents = function () {
                if (this.map) {
                    this.map._geometryFields = this.map._geometryFields || {};
                    this.map._geometryFields[this.fieldId] = this;
                }
                return origSetupGeomanEvents.call(this);
            };
        }

        let placesCoords = {};
        try {
            placesCoords = JSON.parse(placesCoordsEl.textContent || '{}');
        } catch (err) {
            console.warn('TouristicEvent place: could not parse places-coords JSON', err);
            return;
        }

        let formMap = null;
        let geomField = null;
        let pendingPlaceId = null;
        let isApplyingPlace = false;
        let isClearingPlace = false;
        let applyToken = 0;

        function getGeomanApi(map) {
            if (!map) return null;
            return map.gm || (map._drawManager && map._drawManager.getGeoman()) || null;
        }

        function clearPlaceSelection() {
            isClearingPlace = true;
            try {
                if (window.jQuery) {
                    window.jQuery(placeSelect).val(null).trigger('change.select2');
                } else {
                    placeSelect.value = '';
                }
            } finally {
                isClearingPlace = false;
            }
        }

        function saveGeometryValue(geometry) {
            if (geomField && geomField.fieldStore) {
                geomField.fieldStore.save(geometry);
                return;
            }
            const geomInput = document.getElementById('id_geom');
            if (!geomInput) return;
            geomInput.value = geometry ? JSON.stringify(geometry) : '';
            geomInput.dispatchEvent(new Event('change', { bubbles: true }));
            geomInput.dispatchEvent(new Event('input', { bubbles: true }));
        }

        async function removeExistingFeatures(gmApi) {
            const ownedIds = geomField
                ? geomField.gmEvents
                    .map((ev) => ev.id)
                    .filter((id) => id !== undefined && id !== null)
                : [];

            if (gmApi?.features && typeof gmApi.features.delete === 'function') {
                for (const id of ownedIds) {
                    try {
                        await gmApi.features.delete(id);
                    } catch (err) {
                        console.warn('TouristicEvent place: failed to remove previous feature', id, err);
                    }
                }
            } else if (geomField && typeof geomField._removeAllGeomanFeatures === 'function') {
                geomField._removeAllGeomanFeatures();
            }

            if (geomField) {
                if (
                    geomField.options?.customIcon &&
                    typeof geomField._removeAllCustomMarkers === 'function'
                ) {
                    geomField._removeAllCustomMarkers();
                }
                geomField.gmEvents = [];
            }
        }

        async function importPointFeature(gmApi, feature) {
            if (typeof gmApi.features.importGeoJsonFeature === 'function') {
                return await gmApi.features.importGeoJsonFeature(feature);
            }
            if (typeof gmApi.features.addGeoJsonFeature === 'function') {
                try {
                    return await gmApi.features.addGeoJsonFeature(feature);
                } catch (err) {
                    const sourceName =
                        (geomField && typeof geomField._resolveGeomanSourceName === 'function'
                            ? geomField._resolveGeomanSourceName()
                            : null) ||
                        gmApi.features.defaultSourceName ||
                        'gm_main';
                    return await gmApi.features.addGeoJsonFeature({
                        shapeGeoJson: feature,
                        sourceName,
                    });
                }
            }
            if (typeof gmApi.features.addGeoJson === 'function') {
                return await gmApi.features.addGeoJson(feature);
            }
            if (typeof gmApi.features.addFeature === 'function') {
                return await gmApi.features.addFeature(feature);
            }
            if (typeof gmApi.features.add === 'function') {
                return await gmApi.features.add(feature);
            }
            return null;
        }

        async function applyPlace(placeId) {
            const gmApi = getGeomanApi(formMap);
            if (!formMap || !gmApi || !gmApi.loaded || !gmApi.features) {
                pendingPlaceId = placeId;
                return;
            }

            const token = ++applyToken;
            isApplyingPlace = true;
            try {
                if (typeof gmApi.disableDraw === 'function') {
                    gmApi.disableDraw();
                }

                await removeExistingFeatures(gmApi);
                if (token !== applyToken) return;

                const rawCoords = placeId ? placesCoords[String(placeId)] : null;
                if (!Array.isArray(rawCoords) || rawCoords.length < 2) {
                    saveGeometryValue(null);
                    formMap.triggerRepaint();
                    return;
                }

                const coords = [rawCoords[0], rawCoords[1]];
                const featureId =
                    typeof generateUniqueId === 'function'
                        ? generateUniqueId()
                        : 'place-' + Date.now() + '-' + Math.random().toString(36).slice(2);
                const feature = {
                    id: featureId,
                    type: 'Feature',
                    geometry: {
                        type: 'Point',
                        coordinates: coords,
                    },
                    properties: {
                        shape: 'marker',
                    },
                };

                const added = await importPointFeature(gmApi, feature);
                const addedId =
                    typeof added === 'string' || typeof added === 'number'
                        ? added
                        : added?.id || featureId;

                if (token !== applyToken) {
                    if (typeof gmApi.features.delete === 'function') {
                        await gmApi.features.delete(addedId);
                    }
                    return;
                }

                if (typeof gmApi.features.getFeatureById === 'function') {
                    const gmFeature = gmApi.features.getFeatureById(addedId);
                    if (gmFeature && typeof gmFeature.show === 'function') {
                        gmFeature.show();
                    }
                }

                const featureHandle = {
                    id: addedId,
                    getGeoJson: () =>
                        added && typeof added.getGeoJson === 'function'
                            ? added.getGeoJson()
                            : feature,
                };

                if (geomField) {
                    if (typeof geomField._updateEventsHistory === 'function') {
                        geomField._updateEventsHistory({
                            type: 'gm:create',
                            shape: 'marker',
                            feature: featureHandle,
                        });
                    }
                    if (
                        geomField.options?.customIcon &&
                        typeof geomField._addCustomMarkerForFeature === 'function'
                    ) {
                        geomField._addCustomMarkerForFeature(featureHandle);
                    }
                    if (typeof geomField._resetDrawingCoords === 'function') {
                        geomField._resetDrawingCoords();
                    }
                }

                saveGeometryValue(feature.geometry);

                if (typeof gmApi.update === 'function') {
                    gmApi.update();
                }

                formMap.jumpTo({
                    center: coords,
                    zoom: 12,
                });
                formMap.triggerRepaint();
            } finally {
                if (token === applyToken) {
                    isApplyingPlace = false;
                }
            }
        }

        function onGeomanReady() {
            ['gm:create', 'gm:dragend', 'gm:remove'].forEach((eventName) => {
                formMap.on(eventName, () => {
                    if (isApplyingPlace) return;
                    clearPlaceSelection();
                });
            });

            if (pendingPlaceId !== null) {
                const placeIdToApply = pendingPlaceId;
                pendingPlaceId = null;
                setTimeout(() => applyPlace(placeIdToApply), 0);
            }
        }

        window.addEventListener('map:init', function (e) {
            if (!e.detail || e.detail.fieldId !== 'id_geom') {
                return;
            }
            formMap = e.detail.map;
            geomField =
                (formMap._geometryFields && formMap._geometryFields['id_geom']) || null;

            const gmApi = getGeomanApi(formMap);
            if (gmApi && gmApi.loaded && gmApi.features) {
                onGeomanReady();
            } else {
                formMap.once('gm:loaded', onGeomanReady);
            }
        });

        const handlePlaceChange = function () {
            if (isClearingPlace) return;
            applyPlace(placeSelect.value);
        };

        if (window.jQuery) {
            window.jQuery(placeSelect).on('change', handlePlaceChange);
        } else {
            placeSelect.addEventListener('change', handlePlaceChange);
        }
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', initTouristicEventPlaceAutoLocate);
    } else {
        initTouristicEventPlaceAutoLocate();
    }
})();
