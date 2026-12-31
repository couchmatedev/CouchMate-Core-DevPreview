# Konfiguration und Datenaustausch

Der Core-Eintrag in der Home-Assistant-Sidebar öffnet die gemeinsame Navigation mit **Geräte & Funktionen**, **Flow-Leiste** und **Apple TVs & Design**. Dort können Räume, Geräte, Sensorquellen, Hero-Karten, Flow-Inhalte, Profile, gekoppelte Geräte und Hintergründe verwaltet werden. Beim Speichern bleibt die aktuelle Core-Ansicht geöffnet.

**Geräte & Funktionen** ist in die Reiter **Räume**, **Klima**, **Sicherheit & Kameras**, **Geräte** und **Energie** gegliedert. In Klima und Geräte lässt sich der Raum direkt wechseln. Die Geräteliste bietet Suche und eine wählbare Sortierung nach Name oder Typ. Timer, WashData und Hero/Flow liegen in aufklappbaren Bereichen. Das Energie-Dashboard hat einen eigenen Reiter. Die Raumkacheln verwenden, soweit erkennbar, das in Home Assistant gewählte Bereichs-Icon (etwa Herd oder Sofa), sonst ein passendes Icon anhand des Raumnamens. Geräte erhalten Icons aus Typ und Bezeichnung. Alle Reiter teilen weiterhin eine Auswahl und die Schaltfläche **Auswahl speichern** speichert die vollständige Konfiguration.

## Karten rechts im Raum

Im Reiter **Geräte** kannst du unter **Hero, Flow und Karten → Rechter Hero-Bereich** Lichter, Schalter, Rollläden, Szenen und Skripte auswählen und sortieren. Das Feld `hero_right_entity_order` überträgt die Auswahl an Apple TV. Bei leerer Auswahl werden keine weiteren Geräte ergänzt.

## Flow-Leiste konfigurieren

Öffne **Flow-Leiste** und wähle für den gewünschten Raum einen Modus.

- **Automatisch** – passende Aktionen haben Vorrang. Ausgewählte Funktionen füllen freie Plätze.
- **Eigene Inhalte** – ausschließlich die bis zu drei ausgewählten Funktionen in der festgelegten Reihenfolge.
- **Ausblenden** – keine Flow-Leiste für diesen Raum. Die Inhaltsauswahl bleibt gespeichert.

Als Inhalte stehen die dem Raum zugeordneten Lichter, Schalter, Rollläden, Mediaplayer, Szenen und Skripte zur Verfügung. Ausgewählte Inhalte lassen sich sortieren oder entfernen. **Auswahl speichern** übernimmt Modus und Inhalte zusammen. Die neuen Modi erfordern eine CouchMate-App mit Unterstützung für `flow_modes`. Ältere Apps behalten ihr automatisches Verhalten.

Der Core speichert `flow_mode` (`automatic`, `custom`, `hidden`) und `flow_entities` pro Raum in `selection_model.areas`. Die Client-API liefert dazu `flow_modes` und `flow_entity_order`, jeweils nach Home-Assistant-Bereichs-ID. Fehlende oder unbekannte Modi verwenden `automatic`. Lokale Tests mit `python3 -B scripts/test_configurator_save.py` und `python3 -B scripts/test_flow_configuration.py`.

## Home-Assistant-Timer

Im Raumkonfigurator lassen sich `timer.*`-Helfer auswählen. Ein Timer ohne Home-Assistant-Bereich kann genau einem CouchMate-Raum zugeordnet werden. Die Zuordnung wird als `timer_entities` im Auswahlmodell gespeichert. Die Client-API überträgt den Zustand und die Home-Assistant-Attribute `duration`, `finishes_at` und `remaining` wie bei anderen Entitäten. Gekoppelte Clients können ausgewählte Timer über `/api/couchmate/client/service` starten, pausieren, abbrechen, vorzeitig beenden und mit `timer.change` verändern. `timer.start` akzeptiert optional eine positive `duration`, `timer.change` benötigt eine positive oder negative `duration`. Andere Datenfelder sind nicht erlaubt. Lokale Tests mit `python3 -B scripts/test_flow_configuration.py`.

## WashData-Restzeit

Im Raumkonfigurator lassen sich Geräte der Home-Assistant-Integration [WashData](https://github.com/3dg1luk43/ha_washdata) unter **WashData-Geräte** auswählen. Ein WashData-Gerät ohne Home-Assistant-Bereich kann genau einem CouchMate-Raum zugeordnet werden, ohne seine Home-Assistant-Zuordnung zu ändern. Das Auswahlmodell speichert die Geräte-IDs unter `selection_model.areas.<area_id>.washdata_devices`. Der Core überträgt die ausgewählten Anzeige-Sensoren und liefert im gekoppelten Client-Payload `washdata_appliances` mit `device_id`, `name`, `area_id`, `area_name` und `sensor_entity_ids`. Letzteres ordnet die Rollen `state`, `program`, `time_remaining`, `cycle_progress`, `current_phase` und `total_duration` den aktuellen Home-Assistant-Entitäts-IDs zu. Die Zuordnung basiert auf WashDatas Gerätekennung und den stabilen Entity-Registry-Unique-IDs. Umbenannte Entitäten bleiben damit erkennbar. Die Restzeit ist eine von WashData geschätzte Minutenangabe und kein Home-Assistant-`timer.*`.

## Optionales Sicherheits-Dashboard

Unter **Geräte & Funktionen → Sicherheit & Kameras → Sicherheits-Dashboard** lässt sich die Ansicht einschalten. Alarmanlagen (`alarm_control_panel.*`), Kameras/Bilder (`camera.*`/`image.*`) und Tür-/Fensterkontakte (`binary_sensor.*` mit Klasse `door`, `garage_door`, `opening` oder `window`) werden getrennt und ausdrücklich ausgewählt. Ohne Aktivierung werden diese Quellen nicht allein durch die Dashboard-Auswahl übertragen. Die Auswahl liegt unter `selection_model.security_dashboard` mit `enabled`, `alarm_entity_ids`, `camera_entity_ids` und `contact_entity_ids`. Der gekoppelte Client erhält `security_dashboard` mit Alarmzustand, unterstützten Scharf-Modi, PIN-Hinweisen, Kamera-IDs und Kontaktzuständen. `security_only_entity_ids` markiert Quellen, die allein für diese optionale Ansicht freigegeben wurden, damit die Apps sie nicht zusätzlich als normale Raumkacheln rendern. Gekoppelte Geräte können Standbilder ausgewählter Kameras über den Core abrufen.

Nur ausdrücklich für dieses Dashboard gewählte Alarmanlagen lassen sich über `/api/couchmate/client/service` steuern. Erlaubt sind `alarm_disarm` sowie die vom Gerät unterstützten Modi `alarm_arm_home`, `alarm_arm_away`, `alarm_arm_night` und `alarm_arm_vacation`, jeweils für genau eine Anlage. Der Dienst akzeptiert ausschließlich das optionale Feld `data.code`. Erforderliche Codes werden pro Aufruf übergeben, weder gespeichert noch in Client-Fehlern protokolliert. `alarm_trigger` und Custom Bypass sind gesperrt. Home Assistant kann bei einer falschen PIN einen Aufruf ohne Fehler annehmen, obwohl der Zustand unverändert bleibt. Der Client muss den Folgezustand prüfen. Lokale Tests mit `python3 -B scripts/test_security_dashboard.py`.

## Optionales Energie-Dashboard

Unter **Geräte & Funktionen → Energie → Energie-Dashboard** lässt sich die Ansicht einschalten. Voraussetzung sind bereits eingerichtete Stromquellen im Home-Assistant-Bereich **Energie** sowie Recorder-Statistiken. CouchMate übernimmt die dort konfigurierten Netzbezugs-, Einspeise-, Solar- und Batteriespeicher-Statistik-IDs und bei Bedarf auch die dort eingerichteten einzelnen Stromverbraucher. Eine zweite Sensorzuordnung in CouchMate ist nicht erforderlich. Das Opt-in liegt unter `selection_model.energy_dashboard.enabled` und ist standardmäßig aus.

Der gekoppelte Client erhält über `/api/couchmate/client/entities` ein separates `energy_dashboard`-Objekt mit `status`, `period_start`, `period_end`, `as_of`, `unit: "kWh"`, `totals`, `hourly`, `devices` und `latest_data_at`. `totals` und `hourly` verwenden die Recorder-Statistik **Änderung** (`change`) in kWh. Die Rohstände kumulativer Zähler werden nicht als heutiger Verbrauch ausgegeben. Die Rollen heißen `grid_import`, `grid_export`, `solar_production`, `battery_charge`, `battery_discharge` und, sofern berechenbar, `home_consumption`. Fehlende Statistiken bleiben ohne Zahlenwert. Der lokale Tag ist einschließlich Zeitumstellung begrenzt. Die laufende Stunde wird aus Fünf-Minuten-Statistiken ergänzt. Die Recorder-Abfrage läuft im Hintergrund und wird fünf Minuten zwischengespeichert, damit der schnelle Client-Poll nicht auf die Datenbank wartet. Kurz vor der ersten Abfrage ist `status: "loading"` möglich. Ohne Energy-Konfiguration `unconfigured`, ohne Werte `no_statistics`, bei Recorder-Fehlern `recorder_unavailable`.

Die Energieansicht zeigt den heutigen Stromverlauf und die Tagessummen. Kosten, Gas, Wasser und frei wählbare historische Tage sind noch nicht Teil des Vertrags. Lokale Tests mit `python3 -B scripts/test_energy_dashboard.py`.
