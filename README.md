# CouchMate Core Dev Preview

**1.4.0-beta.18** · [Änderungen](CHANGELOG.md) · [English](#english)

CouchMate Core verbindet Home Assistant mit CouchMate auf Apple TV, iPhone und iPad. Du wählst aus, welche Räume und Geräte die Apps verwenden dürfen. Über gemeinsame Profile kannst du die TV-Ansicht am iPhone gestalten und eigene Fotos für den Kunstmodus bereitstellen.

Diese Testversion verwendet dieselbe Domain `couchmate` wie die reguläre Integration. Installiere sie **nicht parallel zum stabilen Core**.

## Update einer vorhandenen Installation

1. Erstelle ein Home-Assistant-Backup.
2. Aktualisiere **CouchMate Core Dev Preview** in HACS und starte Home Assistant vollständig neu.
3. Öffne in der Seitenleiste **CouchMate Core Dev Preview → Apple TVs & Design**. Weise iPhone und Apple TV dasselbe Profil zu, wenn sie Layout und Galerie teilen sollen.
4. Überprüfe die Freigaben der gekoppelten Geräte. Fehlen Schreibrechte, kopple das jeweilige Gerät erneut und bestätige die benötigten Rechte.

**Behalte den Integrationseintrag beim Update.** Das Entfernen der Integration löscht Kopplungen, Einstellungen, Hintergründe und Kunstfotos.

## Erste Installation mit HACS

1. Öffne HACS in Home Assistant und wähle im Menü **Benutzerdefinierte Repositories**.
2. Füge `https://github.com/couchmatedev/CouchMate-Core-DevPreview` als **Integration** hinzu.
3. Lade **CouchMate Core Dev Preview** herunter und starte Home Assistant neu.
4. Wähle **Einstellungen → Geräte & Dienste → Integration hinzufügen** und richte **CouchMate Core Dev Preview** ein.
5. Starte die Kopplung in der CouchMate-App. Vergleiche den angezeigten Code mit der offenen Anfrage unter **Apple TVs & Design** und bestätige die gewünschten Rechte.

## Raumrechte pro Profil

Aktualisiere den bestehenden Core und starte Home Assistant neu. Behalte den Integrationseintrag. Vorhandene Profile, ihre Layouts und Gerätezuordnungen bleiben erhalten. Sie haben zunächst Zugriff auf alle bisher freigegebenen Räume. Eine Raumfreigabe erweitert die Geräteauswahl im Core nie.

1. Öffne als Home-Assistant-Administrator **Apple TVs & Design** im Core. Aktiviere unter **Verbundene Apple TVs & Companion Apps** beim vertrauenswürdigen iPhone **Raumrechte verwalten**. Das Gerät braucht Schreibzugriff auf die Konfiguration und ein Profil mit allen Räumen.
2. Öffne auf dem iPhone **Zuhause → Raumrechte**. Wähle ein Profil oder lege über **Neues Profil** zum Beispiel „Gäste“ an. Deaktiviere **Alle Räume**, wähle die erlaubten Räume und speichere. Eine leere Auswahl sperrt alle Räume. Mit **Alle Räume** sind auch künftige Räume enthalten.
3. Wähle unter **Zugewiesene Geräte** den Apple TV und weise ihm das Profil zu. Alle Geräte im Profil übernehmen die Änderung bei der nächsten Synchronisierung. Unter **Apple TVs & Design → Profile → Raumrechte** kannst du die Freigabe auch direkt im Core ändern. Verwende iOS 1.1 (10) und tvOS 1.1 (27) oder neuer.

Das Verwaltungsrecht gilt für alle Profile und Gerätezuordnungen. Sobald du dem verwaltenden iPhone ein eingeschränktes Profil zuweist oder sein Profil einschränkst, erlischt es. Nur ein Administrator im Core kann es erneut erteilen. Profilwechsel erfolgen pro gekoppeltem Gerät. Am gemeinsam verwendeten Apple TV findet kein automatischer Personenwechsel statt.

Bei eingeschränkten Profilen prüft der Core Raum und Gerät auch bei Steuerbefehlen. Er hält raumübergreifende Gruppen, Szenen, Skripte, Hausübersichten zu Energie und Sicherheit, Wetter und Diagnosebilder zurück. Für erlaubte Kameras stehen Standbilder zur Verfügung. Bereits abgerufene Inhalte und bestehende Stream-Links lassen sich nicht rückwirkend sperren. Galerie und Zuhause-Hintergrund bleiben profilweit bzw. hausweit sichtbar. Prüfe bei Bedarf auch die Folgeaktionen eigener Home-Assistant-Automationen. Apple Home verwaltet seine Rechte separat. In der kombinierten Ansicht zeigt CouchMate bei eingeschränkten Profilen nur Core-Inhalte.

## Lichtfavoriten für neue Räume

Öffne als Home-Assistant-Administrator **Geräte & Funktionen → Räume → Favoriten automatisch vorschlagen**. Prüfe die Vorauswahl und die Begründungen. Entferne Häkchen für Räume oder einzelne Lichter, wähle Alternativen und ändere die Reihenfolge mit den Pfeilen. **Übernehmen** speichert die Auswahl direkt und gibt die bestätigten Lichtfunktionen für gekoppelte Geräte frei. **Abbrechen** ändert nichts.

Der Core bevorzugt Lichtgruppen und Hauptbeleuchtung. Er berücksichtigt auch dimmbare und farbige Lampen sowie Schalter mit erkennbarem Lichtbezug. Er schlägt höchstens drei Favoriten pro Raum vor. Die Auswertung läuft lokal ohne Nutzungsverlauf. Gruppen mit fehlenden, ausgeschlossenen oder raumfremden Mitgliedern werden übersprungen, wenn die Mitgliederliste bekannt ist.

Bestehende Räume, Freigaben und manuelle Einstellungen in den Profilen bleiben erhalten. Auch bewusst leere Listen und ausgeblendete Räume zählen als eingerichtet. Der Core prüft die Auswahl beim Speichern erneut. Wenn sie veraltet ist, lade die Ansicht neu. Geräte lassen sich anschließend wie gewohnt unter **Geräte** bearbeiten.

Apple TV übernimmt ab **tvOS 1.1 (26)** die Vorgaben für jeden Raum einzeln. Eine persönliche Reihenfolge hat Vorrang.

## Layout und Kunstmodus

**Layout** – Tippe auf dem iPhone in der TV-Vorschau eine Karte an. Du kannst Lichter und Schalter im mittleren Bereich verschieben, Geräte ersetzen und die Kartengröße ändern. Mit **Speichern** übernimmt der Core die Änderungen für das zugewiesene Profil. Die Leuchtfarbe und die Intensität der Raumansicht lassen sich auch direkt auf Apple TV einstellen.

**Kunstmodus** – Wähle unter **Hintergründe → Kunstmodus** eigene Fotos aus und öffne den Kunstmodus auf Apple TV. Die Galerie enthält bis zu 30 Fotos pro Profil. Die Raumhintergründe bleiben davon unabhängig. Der Core speichert bearbeitete JPEGs ohne EXIF-Metadaten unter `config/couchmate/art/`. Ein Upload darf höchstens 10 MiB groß sein. Die Bildverarbeitung benötigt Pillow.

| Funktion | Erforderliche Freigabe |
| --- | --- |
| Layout am iPhone speichern | `configuration:write` |
| Reihenfolge und Hero-Glow am Apple TV ändern | `dashboard:write` oder `configuration:write` |
| Raumhintergründe und Kunstfotos hochladen oder löschen | `backgrounds:write` |
| Fotos ansehen | Gültige Kopplung mit dem zugewiesenen Profil |

## Räume und Funktionen

- **Geräte & Funktionen** – Wähle Räume, Klimaquellen, Geräte, Kameras und Sensoren. Lege fest, welche Karten im mittleren und im rechten Bereich der Raumansicht erscheinen.
- **Flow-Leiste** – Nutze automatische Vorschläge, wähle bis zu drei eigene Aktionen pro Raum oder blende die Leiste aus.
- **Timer und WashData** – Ordne Timer und Waschgeräte einem Raum zu. Die Restzeit von WashData ist eine Schätzung.
- **Energie** – Aktiviere die optionale Tagesansicht für Stromverbrauch, Solarertrag, Netz und Speicher. Sie verwendet die in Home Assistant eingerichteten Energiequellen und Recorder-Statistiken.
- **Sicherheit & Kameras** – Wähle Alarmanlagen, Kameras sowie Tür- und Fensterkontakte für das optionale Sicherheits-Dashboard aus. Quellen, die du ausschließlich dafür freigibst, bleiben in den normalen Raumkarten ausgeblendet.

## English

CouchMate Core connects Home Assistant to CouchMate on Apple TV, iPhone and iPad. Choose the rooms and devices to share, then assign devices to a common profile to share the TV layout and the Art Mode gallery.

Install this preview **instead of, not alongside the stable Core**. Both use the same Home Assistant domain.

### Update

Back up Home Assistant, update the existing HACS installation and restart Home Assistant. Keep the existing integration entry. Removing it deletes pairings, settings, backgrounds and gallery photos. Check the assigned profile and permissions under **Apple TVs & Design**. If an older pairing lacks write access, pair that device again and approve the requested permissions.

### First installation

1. In HACS, open **Custom repositories** and add `https://github.com/couchmatedev/CouchMate-Core-DevPreview` as an **Integration**.
2. Download **CouchMate Core Dev Preview** and restart Home Assistant.
3. Go to **Settings → Devices & services → Add integration** and select **CouchMate Core Dev Preview**.
4. Request pairing in CouchMate. Match the pairing code under **Apple TVs & Design**, approve the required permissions and assign a profile.

### Room access by profile

Update the existing Core installation and restart Home Assistant. Keep the integration entry. Existing profiles, layouts and assignments stay intact. Profiles initially retain access to all rooms shared in Core. Room access can only narrow the global device selection.

1. As a Home Assistant administrator, open **Apple TVs & Design** in Core. Enable **Raumrechte verwalten** for a trusted iPhone under **Verbundene Apple TVs & Companion Apps**. The iPhone needs configuration write access and an unrestricted profile.
2. On iPhone, open **Home → Room access**. Choose a profile or tap **New profile**. Turn off **All rooms**, select allowed rooms and save. An empty selection blocks every room. **All rooms** includes future rooms.
3. Under **Assigned devices**, tap an Apple TV and assign its profile. Changes apply to all devices on that profile at the next sync. You can also edit permissions under **Apple TVs & Design → Profile → Raumrechte** in Core. Use iOS 1.1 (10) and tvOS 1.1 (27) or newer.

Management covers every profile and device assignment. Restricting the manager's own profile or assigning the iPhone to a restricted profile revokes this privilege. Only a Core administrator can restore it. Profiles are assigned to paired devices. CouchMate does not identify individual viewers on a shared Apple TV.

Core checks devices and rooms on each command. Restricted profiles exclude cross-room groups, scenes, scripts, whole-home energy and security dashboards, weather and diagnostic screenshots. Allowed cameras provide snapshots only. Previously fetched content and issued stream links cannot be revoked retroactively. Gallery photos remain shared within the profile, and the home background remains shared across the home. Check the downstream effects of your Home Assistant automations. Apple Home has separate permissions. Combined mode shows only Core content for restricted profiles.

### Light favorites for new rooms

As a Home Assistant administrator, open **Geräte & Funktionen → Räume → Favoriten automatisch vorschlagen**. Review up to three suggested lights per new room. Deselect rooms or lights, choose alternatives and adjust the order with the arrows. **Übernehmen** immediately shares the checked controls with paired devices. **Abbrechen** leaves the selection unchanged.

Suggestions use local lighting metadata and explicit group membership. Existing room configurations, exclusions and profile selections are preserved. Starting with **tvOS 1.1 (26)**, personal orders override Core defaults room by room, including deliberately empty selections.

### Using the apps

Open **Layout** on iPhone to select and move cards directly in the TV preview. Save the layout with `configuration:write`. Apple TV can update the order and glow with `dashboard:write` or `configuration:write`.

To display your own pictures, upload them under **Backgrounds → Art Mode** on iPhone or iPad. Open Art Mode on an Apple TV assigned to the same profile. Paired devices can see their profile's gallery. Uploading and deleting photos requires `backgrounds:write`. Core stores up to 30 processed JPEGs per profile, independently of room backgrounds. Each upload is limited to 10 MiB. Image processing requires Pillow.

## Integration

- Domain: `couchmate`
- Folder: `custom_components/couchmate`
- [Dashboard layout API](docs/dashboard-layout-api.md)
- [Konfiguration und Datenaustausch](docs/configuration.md)

### Local checks

Use Python 3.11 or later with Pillow and Node.js. Each test script runs with its own Home Assistant test adapters.

```sh
python3 -B scripts/validate_release.py
node scripts/check_embedded_js.mjs
for test in scripts/test_*.py; do
  python3 -B "$test" || exit 1
done
```
