"""UI translations (shown when Blender's interface language is changed).

Each English string maps to (German, French, Italian, Spanish). Tooltips stay
English; labels, buttons, menus and panel names are translated.
"""

import bpy

LOCALES = ("de_DE", "fr_FR", "it_IT", "es")
# Blender looks strings up per context: "*" for labels and properties,
# "Operator" for operator names and buttons.
CONTEXTS = ("*", "Operator")

STRINGS = {
    # panels and sections
    "Object Recreator": ("Objekt-Nachbau", "Recréateur d'objets", "Ricreatore di oggetti", "Recreador de objetos"),
    "Objects": ("Objekte", "Objets", "Oggetti", "Objetos"),
    "Mesh Data": ("Netzdaten", "Données de maillage", "Dati mesh", "Datos de malla"),
    "Materials": ("Materialien", "Matériaux", "Materiali", "Materiales"),
    "Script": ("Skript", "Script", "Script", "Script"),
    "Keep": ("Behalten", "Conserver", "Mantieni", "Conservar"),
    # scope
    "Scope": ("Bereich", "Portée", "Ambito", "Alcance"),
    "Selected": ("Ausgewählt", "Sélection", "Selezionati", "Seleccionados"),
    "Visible": ("Sichtbar", "Visibles", "Visibili", "Visibles"),
    "Collection": ("Sammlung", "Collection", "Collezione", "Colección"),
    "Scene": ("Szene", "Scène", "Scena", "Escena"),
    "%d object(s) in scope": ("%d Objekt(e) im Bereich", "%d objet(s) concerné(s)", "%d oggetto/i nell'ambito",
                              "%d objeto(s) en el ámbito"),
    "Nothing to export": ("Nichts zu exportieren", "Rien à exporter", "Niente da esportare", "Nada que exportar"),
    # buttons / operators
    "Export Script (.py)": ("Skript exportieren (.py)", "Exporter le script (.py)", "Esporta script (.py)",
                            "Exportar script (.py)"),
    "Text Block": ("Textblock", "Bloc de texte", "Blocco di testo", "Bloque de texto"),
    "Clipboard": ("Zwischenablage", "Presse-papiers", "Appunti", "Portapapeles"),
    "Test in New Scene": ("In neuer Szene testen", "Tester dans une nouvelle scène", "Prova in una nuova scena",
                          "Probar en escena nueva"),
    "Export Recreation Script": ("Nachbau-Skript exportieren", "Exporter le script de recréation",
                                 "Esporta script di ricreazione", "Exportar script de recreación"),
    "Export to Text Block": ("In Textblock exportieren", "Exporter vers un bloc de texte",
                             "Esporta in un blocco di testo", "Exportar a bloque de texto"),
    "Copy Recreation Script": ("Nachbau-Skript kopieren", "Copier le script de recréation",
                               "Copia script di ricreazione", "Copiar script de recreación"),
    "Copy as Recreation Script": ("Als Nachbau-Skript kopieren", "Copier comme script de recréation",
                                  "Copia come script di ricreazione", "Copiar como script de recreación"),
    "Run Recreation Script": ("Nachbau-Skript ausführen", "Exécuter un script de recréation",
                              "Esegui script di ricreazione", "Ejecutar script de recreación"),
    "Recreation Script (.py)": ("Nachbau-Skript (.py)", "Script de recréation (.py)", "Script di ricreazione (.py)",
                                "Script de recreación (.py)"),
    "Reset Options": ("Optionen zurücksetzen", "Réinitialiser les options", "Ripristina opzioni",
                      "Restablecer opciones"),
    "Open Folder": ("Ordner öffnen", "Ouvrir le dossier", "Apri cartella", "Abrir carpeta"),
    "Export Warnings": ("Export-Warnungen", "Avertissements d'export", "Avvisi di esportazione",
                        "Advertencias de exportación"),
    "All %d Warnings": ("Alle %d Warnungen", "Les %d avertissements", "Tutti i %d avvisi",
                        "Las %d advertencias"),
    # object options
    "Modifiers": ("Modifikatoren", "Modificateurs", "Modificatori", "Modificadores"),
    "Apply Modifiers": ("Modifikatoren anwenden", "Appliquer les modificateurs", "Applica modificatori",
                        "Aplicar modificadores"),
    "Dependencies": ("Abhängigkeiten", "Dépendances", "Dipendenze", "Dependencias"),
    "Children": ("Kinder", "Enfants", "Figli", "Hijos"),
    "Collections": ("Sammlungen", "Collections", "Collezioni", "Colecciones"),
    "Parenting": ("Elternbeziehungen", "Parentage", "Parentela", "Emparentado"),
    "Constraints": ("Beschränkungen", "Contraintes", "Vincoli", "Restricciones"),
    "Animation": ("Animation", "Animation", "Animazione", "Animación"),
    "Custom Props": ("Eigene Eigenschaften", "Propriétés perso.", "Proprietà pers.", "Propiedades pers."),
    "Visibility": ("Sichtbarkeit", "Visibilité", "Visibilità", "Visibilidad"),
    "Other Types as Mesh": ("Andere Typen als Netz", "Autres types en maillage", "Altri tipi come mesh",
                            "Otros tipos como malla"),
    # mesh options
    "Sharp Edges": ("Scharfe Kanten", "Arêtes vives", "Spigoli netti", "Bordes afilados"),
    "Shading": ("Schattierung", "Ombrage", "Ombreggiatura", "Sombreado"),
    "UV Seams": ("UV-Nähte", "Coutures UV", "Cuciture UV", "Costuras UV"),
    "Creases": ("Falten", "Plis", "Pieghe", "Pliegues"),
    "UV Maps": ("UV-Maps", "Cartes UV", "Mappe UV", "Mapas UV"),
    "Colors": ("Farben", "Couleurs", "Colori", "Colores"),
    "Normals": ("Normalen", "Normales", "Normali", "Normales"),
    "Vertex Groups": ("Vertexgruppen", "Groupes de sommets", "Gruppi di vertici", "Grupos de vértices"),
    "Shape Keys": ("Formschlüssel", "Clés de forme", "Chiavi forma", "Claves de forma"),
    "Attributes": ("Attribute", "Attributs", "Attributi", "Atributos"),
    # shading options
    "Node Trees": ("Node-Bäume", "Arbres de nœuds", "Alberi di nodi", "Árboles de nodos"),
    "Images": ("Bilder", "Images", "Immagini", "Imágenes"),
    "World": ("Welt", "Monde", "Mondo", "Mundo"),
    "Reference Files": ("Dateien verknüpfen", "Référencer les fichiers", "Riferimento ai file",
                        "Referenciar archivos"),
    "Embed Packed": ("Gepackte einbetten", "Intégrer les empaquetées", "Incorpora impacchettate",
                     "Incrustar empaquetadas"),
    "Embed All": ("Alle einbetten", "Tout intégrer", "Incorpora tutte", "Incrustar todas"),
    # script options
    "Format": ("Format", "Format", "Formato", "Formato"),
    "Packed": ("Gepackt", "Compressé", "Compresso", "Comprimido"),
    "Skip Defaults": ("Nur Änderungen", "Omettre défauts", "Solo modifiche", "Solo cambios"),
    "Compact": ("Kompakt", "Compact", "Compatto", "Compacto"),
    "Readable": ("Lesbar", "Lisible", "Leggibile", "Legible"),
    "Float Decimals": ("Dezimalen", "Décimales", "Decimali", "Decimales"),
    "Target": ("Ziel", "Cible", "Destinazione", "Destino"),
    "Original Collections": ("Originale Sammlungen", "Collections d'origine", "Collezioni originali",
                             "Colecciones originales"),
    "New Collection": ("Neue Sammlung", "Nouvelle collection", "Nuova collezione", "Nueva colección"),
    "Active Collection": ("Aktive Sammlung", "Collection active", "Collezione attiva", "Colección activa"),
    "Collection Name": ("Sammlungsname", "Nom de la collection", "Nome collezione", "Nombre de colección"),
    "Clear Scene First": ("Szene vorher leeren", "Vider la scène avant", "Svuota prima la scena",
                          "Vaciar la escena antes"),
    "Select Result": ("Ergebnis auswählen", "Sélectionner le résultat", "Seleziona risultato",
                      "Seleccionar resultado"),
    "Note": ("Notiz", "Note", "Nota", "Nota"),
    # export summary
    "%d objects": ("%d Objekte", "%d objets", "%d oggetti", "%d objetos"),
    "%d meshes": ("%d Netze", "%d maillages", "%d mesh", "%d mallas"),
    "%d curves": ("%d Kurven", "%d courbes", "%d curve", "%d curvas"),
    "%d materials": ("%d Materialien", "%d matériaux", "%d materiali", "%d materiales"),
    "%d node groups": ("%d Node-Gruppen", "%d groupes de nœuds", "%d gruppi di nodi", "%d grupos de nodos"),
    "%d images": ("%d Bilder", "%d images", "%d immagini", "%d imágenes"),
    "%d armatures": ("%d Armaturen", "%d armatures", "%d armature", "%d armaduras"),
    "%d actions": ("%d Aktionen", "%d actions", "%d azioni", "%d acciones"),
    "%d verts": ("%d Vertices", "%d sommets", "%d vertici", "%d vértices"),
    # preferences
    "Default Folder": ("Standardordner", "Dossier par défaut", "Cartella predefinita", "Carpeta predeterminada"),
    "File Name": ("Dateiname", "Nom de fichier", "Nome file", "Nombre de archivo"),
    "Show Text Block": ("Textblock anzeigen", "Afficher le bloc de texte", "Mostra blocco di testo",
                        "Mostrar bloque de texto"),
    "Print Warnings": ("Warnungen ausgeben", "Afficher les avertissements", "Stampa avvisi",
                       "Mostrar advertencias"),
}


def _build():
    table = {locale: {} for locale in LOCALES}
    for english, translated in STRINGS.items():
        for locale, text in zip(LOCALES, translated):
            for context in CONTEXTS:
                table[locale][(context, english)] = text
    return table


def register():
    bpy.app.translations.register(__package__, _build())


def unregister():
    bpy.app.translations.unregister(__package__)
