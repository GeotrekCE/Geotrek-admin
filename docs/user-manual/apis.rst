====
APIs
====

.. image:: ../images/user-manual/api-ecosystem.png

API Geotrek
===========

Geotrek dispose d’une API (Application Programming Interface) qui sert à exposer les données stockées dans une instance de Geotrek-admin au format JSON ou GeoJSON, dans le but de pouvoir la faire communiquer avec d'autres outils, systèmes et plateformes et ainsi échanger des données.

Cette API permet à toute structure tierce de récupérer des données et de les intégrer dans son système ou ses applications.

À ce jour de nombreux partenaires des structures utilisatrices de l’application Geotrek ont déjà utilisé cette API pour intégrer les données dans leurs outils. C'est aussi cette API qui est utilisée pour alimenter dynamiquement les outils Geotrek-rando-v3 et Geotrek-widget.

L'API Geotrek est le point central pour permettre les interconnexions avec divers services. Grâce à cette interface de données, Geotrek s'est positionné comme un point central dans un écosystème de solutions de gestion et promotion des activités de pleine nature.

- L'API d'une instance Geotrek-admin et sa documentation sont disponibles à l'adresse ``[URL_GEOTREK-ADMIN]/api/v2/``.  
- Exemple de l'instance Geotrek-admin de démo : https://demo-admin.geotrek.fr/api/v2/.
- Les objets principaux de valorisation sont accessibles sur les routes ``/trek`` (itinéraires de rando), ``/poi`` (points d'intérêt de itinéraires), ``/outdoor_site`` et ``/outdoor_course`` (sites et parcours Outdoor), ``/touristiccontent`` et ``/touristicevent``. 
- Ils sont filtrables par Bbox géographique, par zonage géographique ou autour d'un point, par langue, par thème, par structure ou portail, par proximité ou lien avec d'autres objets, par date de création ou de mise à jour, en plus des champs de filtrage spécifiques aux champs de chaque objet (type, pratique, niveau, etc.). 
- Il est aussi possible de limiter les champs renvoyés pour réduire la taille des réponses de l'API, ou de choisir si la réponse est au format JSON ou GeoJSON.
- Chaque route renvoie l'ensemble des propriétés des objets qu'elle concerne. Elle renvoie aussi les URL des éventuels médias associés à chaque objet, ainsi que les URL de leur tracé aux formats GPX et KML, de l'URL de leur profil altimétrique et de leur contenu au format PDF.
- Plusieurs champs sont liés à des typologies (pratiques, niveaux de difficultés, communes, thèmes, types de parcours, types de POI...). Celles-ci sont renvoyées sous forme d'identifiant faisant référence à une autre route dédiée pour en avoir le détail et notamment le libellé correspondant.
- Chaque instance de Geotrek-admin a la même structure d'API (sous réserve d'être dans une version identique, identifiable sur la route ``[URL_GEOTREK-ADMIN]/api/v2/version``, mais les valeurs des typologies peuvent varier d'une instance à une autre si elles ont été adaptées au contexte local.
- Des routes complémentaires permettent d'accéder à des objets complémentaires comme les lieux de renseignement, les signalétiques et aménagements publiés, les vues HD, les zones de vigilance, etc.
- Exemple des itinéraires de VTT du Geotrek-admin du Parc national des Écrins, de niveau facile et moyen (au format GeoJSON et limité aux 3 premiers résultats) : https://geotrek-admin.ecrins-parcnational.fr/api/v2/trek/?format=geojson&difficulty_min=2&difficulty_max=3&practices=2&page_size=3.
- A noter que ce n'est pas parce que les contenus d'un Geotrek-admin sont accessibles sur son API qu'ils sont librement réutilisables. Sauf mention contraire ou indication d'une licence libre, des droits d'auteur peuvent s'appliquer sur les textes et médias, et sont à vérifier avec les gestionnaires et propriétaires des données. 

.. seealso::

   Pour changer les paramètres d'accès de l'API, référez vous à cette section :ref:`API <api>`

APIs externes
=============

.. _geotrek-cirkwi-api:

Geotrek et Cirkwi
-------------------------------

Geotrek-admin est capable de produire un flux des itinéraires et POIs présents dans sa BDD au format Cirkwi.

Depuis cette version, 2 flux sont automatiquement générés par Geotrek-admin au format attendu par Cirkwi :

- [URL_GEOTREK-ADMIN]/api/cirkwi/circuits.xml
- [URL_GEOTREK-ADMIN]/api/cirkwi/pois.xml

.. hint::

   - **Exclure les POI du flux pour ne diffuser que les randonnées**. Pour cela, ajouter le paramètre ``?withoutpois=1`` à la fin de l'URL (``https://XXXXX/api/cirkwi/circuits.xml?withoutpois=1``).

   - **Filtrer les POI du flux par structure**. Pour cela, ajouter le paramètre ``?structures=<identifiant_de_la_structure>`` à la fin de l'URL (``https://XXXXX/api/cirkwi/pois.xml?structures=2``). Vous pouvez filtrer avec plusieurs structures : en séparant les identifiants par des virgules (``https://XXXXX/api/cirkwi/pois.xml?structures=2,5,3``).

   - **Filtrer les randonnées du flux par structure et par portail**. Pour cela, ajouter le paramètre ``?structures=<identifiant_de_la_structure>`` ou ``?portals=<identifian_de_la_structure>`` à la fin de l'URL (``https://XXXXX/api/cirkwi/circuits.xml?portals=3``).

   - **Exclure du flux les randonnées provenant de sources externes à Geotrek-admin**. Ce filtre est notamment nécessaire pour ne pas renvoyer à Cirkwi les randonnées qui en proviennent déjà. Pour cela, ajouter le paramètre ``?include_externals=false`` à la fin de l'URL (``https://XXXXX/api/cirkwi/circuits.xml?include_externals=false``).

   - **Cumuler ces différents filtres**, en séparant les valeurs par un ``&`` (``https://XXXXX/api/cirkwi/circuits.xml?portals=3&structures=1&include_externals=false``).

Le référentiel CIRKWI a été intégré dans 3 tables accessibles dans le module de configuration (à ne pas modifier) :

.. figure:: ../images/user-manual/cirkwi-tables.png
   :alt: Ensemble des champs paramétrables pour le référentiel CIRKWI
   :align: center

   Ensemble des champs paramétrables pour le référentiel CIRKWI

Si vous ne souhaitez pas utiliser les valeurs par défaut ou avez créez vos propres typologies, il faut que vous renseigniez les correspondances entre les catégories de votre Geotrek et celles de Cirkwi dans le module de configuration, comme indiqué `dans ce ticket Github <https://github.com/GeotrekCE/Geotrek-admin/issues/806>`_.

* Pratique >> locomotion/loisirs
* Accessibilite >> thematiques/tags
* Themes >> thematiques/tags
* Types de POI >> Categories POI

Les correspondances avec les valeurs de ces 3 tables sont donc à renseigner dans les tables Geotrek des Pratiques, Accessibilités, Thèmes et Types de POI.

Ce même flux est aussi utilisable pour alimenter directement la plateforme Cirkwi (`voir cette page <https://pro.cirkwi.com/importez-vos-donnees-geotrek-dans-cirkwi/>`_).

.. seealso::

    - Geotrek-admin dispose aussi d'une API générique permettant d'accéder aux contenus d'une instance à l'adresse ``[URL_GEOTREK-ADMIN]/api/v2/``
    - Pour importer des itinéraires et contenus touristiques depuis CIRKWI, se référer à la section :ref:`Import from Cirkwi<cirkwi-parsers>`.

Geotrek et APIDAE
-----------------

Il existe plusieurs passerelles entre la plateforme d'informations touristiques APIDAE et Geotrek.

APIDAE vers Geotrek
~~~~~~~~~~~~~~~~~~~

Actuellement, certains contenus touristiques peuvent être synchronisés automatiquement avec une base APIDAE. Il s'agit des contenus situés dans les catégories suivantes :

* Contenus touristiques (hébergements, restaurants, produits du territoire, lieux de visites...)
* Evénements touristiques (expositions, conférences, sorties...)

Les contenus touristiques peuvent aussi être synchronisés depuis des flux Tourinsoft ou Esprit Parc National.

Il est également possible de mettre en place des passerelles pour importer des POIs, des lieux de renseignement, des aménagements ainsi que des randonnées d'APIDAE vers Geotrek. Il est aussi possible d'enrichir le lien avec les contenus touristiques pour avoir par exemple d'autres catégories.

.. seealso::

   Pour configurer APIDAE, se référer à cette section : :ref:`Import from APIDAE<apidae-parsers>`

Geotrek vers APIDAE
~~~~~~~~~~~~~~~~~~~

Il existe aussi un lien dans l'autre sens, permettant d'importer automatiquement vers APIDAE les itinéraires existants dans une instance Geotrek.

L'API permet de connecter une instance Geotrek pour importer des itinéraires vers les objets de type "Équipements" dans APIDAE.

Les randonnées VTT, trail, vélo et les tours itinérants sont également intégrés dans la passerelle.

.. seealso::

   Pour plus d'information, se référer à la documentation en ligne de `Sitourisme <https://github.com/GeotrekCE/Sitourisme#sitourisme-paca-api>`_.


Sensitivity module (or Biodiv'Sports)
-------------------------------------

.. note::

  You can play with API using Biodiv'Sports widget tool: https://biodivsports-widget.lpo-aura.org/

The Geotrek API provides a set of parameters that can be used to filter and sort data. There is a Swagger documentation (see :ref:`application-settings` to enable it on your instance if needed) existing to test and browse those parameters that can be found at this address: ``/api/v2/``.

This section focuses on some common parameters useful to work with sensitivity information and gives details about some endpoints.

.. _commons-parameters:

Commons parameters
~~~~~~~~~~~~~~~~~~~

If ``language`` parameter is provided, API returns directly translated fields, else, a dictionnary of traductions is returned

e.g. ``/api/v2/sensitivearea_practice/1/?``


.. code-block:: JSON

   {
      "id":1,
      "name":{
      "fr":"Terrestre",
      "en":"Land",
      "it":null
      }
   }


e.g. ``/api/v2/sensitivearea_practice/1/?language=en``


.. code-block:: JSON

   {
      "id":1,
      "name":"Land"
   }

.. _sport-practices:

Sport practices
~~~~~~~~~~~~~~~~

List of sport practices

``/api/v2/sensitivearea_practice/``

e.g. https://biodiv-sports.fr/api/v2/sensitivearea_practice/


Sensitive areas
~~~~~~~~~~~~~~~~

List of sensitive areas

``/api/v2/sensitivearea/``

The default output format is ``json``. To obtain output in ``geojson`` format, simply add the ``format=geojson`` parameter.

``/api/v2/sensitivearea/?format=geojson``

e.g. https://biodiv-sports.fr/api/v2/sensitivearea/?format=geojson

   **Filtering data**

   Data can be filtered through these parameters:

   - ``language`` : API language (see :ref:`Commons parameters <commons-parameters>`)

   - Expected values: ``fr``, ``en``, ``es`` or ``it``
   - e.g. ``/api/v2/sensitivearea/?language=fr``

   - ``period`` : Sensitivy period (months list)

   - Expected values: List of month numbers (from 1 to 12), comma separated
   - e.g. ``/api/v2/sensitivearea/?period=4,5,6,7``

   - ``practices`` : Sport practices

   - Expected values: List of practices ids (see :ref:`Sport practices <sport-practices>`)
   - e.g. ``/api/v2/sensitivearea/?practices=1,2``

   - ``structure`` : Organization that declared the sensitive area.

   - Expected values: List of structures ids
   - e.g. ``/api/v2/sensitivearea/?structures=1,2``

   - ``in_bbox``

   - Expected values: List of bbox coordinates (respectively longitude and latitude South-West then North-East corner), comma separated.
   - e.g. ``/api/v2/sensitivearea/?in_bbox=5.0,45.0,6.0,46.0``

   Full example https://biodiv-sports.fr/api/v2/sensitivearea/?format=geojson&language=fr&practices=1,2&period=4,5,6,7&in_bbox=5.0,45.0,6.0,46.0

   **Filtering fields**

   - ``fields``: List of expected fields (see :ref:`Field Descriptions <FielDesc>`)

   - Expected values: List of field names, comma separated
   - e.g. ``/api/v2/sensitivearea/?fields=name,geometry``

   - ``omit``: List of excluded fields (see :ref:`Field Descriptions <FielDesc>`)

   - Expected values: List of field names, comma separated
   - e.g. ``/api/v2/sensitivearea/?omit=name,geometry``

   .. warning::
      **GeoJSON** format expect at least `id` and `geometry` fields.

   .. _FielDesc:

   **Field descriptions**


   - ``id`` : local unique identifier of the sensitive area (integer).
   - ``name`` : Area name (string).
   - ``description`` : Area description (string in HTML format).
   - ``period`` : Area occupancy for each of the 12 months of the year (ordered array of 12 Booleans).
   - ``contact`` : Contact for further information about the sensitive area (string in HTML format).
   - ``practices``: sports practices concerned by the hotspot (array of identifiers).
   - ``info_url`` : URL containing further information about the area (URL).
   - ``structure`` : Structure or acronyme that provided information on the area (string).
   - ``elevation`` : Elevation used to define area sensitivity volume (globally elevation, buffer radius for areas declared as Point).
   - ``geometry`` : Area GeoJSON geometry. Type is always "Polygon".
   - ``species_id``: species identifier or null for regulatory areas.
   - ``kml_url`` : URL of the downloadable KML file representing this regulatory zone.
   - ``openair_url`` : URL of the downloadable OpenAir file representing the regulatory zone (available only for aerial activities).
   - ``attachment`` : List of area attachment files.
   - ``rules`` : List of regulatory rules.
   - ``update_datetime``: last update timestamp.
   - ``create_datetime``: create timestamp.

.. note::
   Species informations are commons for each species areas sharing the same ``species_id`` value, also share the same values for the ``name``, ``period``, ``practices`` and ``info_url`` fields.



