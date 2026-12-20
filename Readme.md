# Homelab z Argo CD

Klaster odtwarza się z [homelab-proxmox](https://github.com/tomaszbawor/homelab-proxmox) przez `mise run up`. Repozytorium infrastruktury zawiera konfigurację Terraform, zadania mise, zaszyfrowaną tożsamość klastra i submoduł z manifestami startowymi. Aplikacje śledzą główną gałąź tego repozytorium. Argo automatycznie stosuje zmiany i usuwa zasoby wycofane z Git.

## Konfiguracja

- `bootstrap/argo-cd` przypina wersję Argo CD i włącza Helm w Kustomize. Instalacja CRD używa server-side apply.
- `projects` definiuje projekty i ApplicationSets. Pliki `apps/*/overlays/*/config.json` rejestrują aplikacje. Ponowienia synchronizacji obsługują rozruch CRD, klas pamięci i przestrzeni nazw.
- `apps/secrets` zawiera operator SOPS ograniczony do przestrzeni `secrets`. Reflector przekazuje wskazane sekrety tylko do wymienionych przestrzeni. Token Cloudflare trafia osobno przez `mise run tls`.
- `apps/servarr/base/init.py` przygotowuje aplikacje przed startem. Recyclarr uzgadnia profile we wtorki o 03:15 UTC. Zadanie `media-settings` uruchamia `configure.py` co sześć godzin. Po zmianach uruchom `mise run configure` z repozytorium infrastruktury, aby od razu zastosować ustawienia.
- Konfiguracja przez API dodaje brakujące indeksery i integracje. Usuwanie pozycji z listy w Git nie kasuje istniejących wpisów. Konta, profil napisów i biblioteki powstają podczas inicjalizacji. Rotację haseł istniejących kont trzeba skoordynować z ustawieniami w aplikacjach.
- Jellyfin montuje media tylko do odczytu. Cleanuparr pracuje w trybie symulacji.

## Dane i weryfikacja

Bazy działają na indywidualnych wolumenach RWO Longhorna. Wspólny wolumen NFS udostępnia katalogi `/media/downloads`, `/media/tv` i `/media/movies`. Nie zmieniaj identyfikatora wolumenu mediów podczas odtwarzania aplikacji. Kopie Longhorna obejmują podłączone wolumeny grupy domyślnej. Dane mediów wymagają osobnej kopii na Synology.

Uruchom `mise run validate` z repozytorium infrastruktury. Renderowanie Helm odbywa się w katalogu tymczasowym. Nie zapisuj odszyfrowanych sekretów w tym drzewie.

## Harmonogram qBittorrenta

Kontener `download-window` ustawia trzy miejsca w kolejce pobierania od 01:00 do 07:00 w strefie Europe/Warsaw. Poza tym oknem ustawia zero i co minutę cofa wymuszenie startu nieukończonych pobrań. Seedowanie i ręcznie zatrzymane zadania zachowują swój stan. Przy starcie poda kolejka jest zamknięta do pierwszego sprawdzenia czasu. Godziny i limit są w `apps/servarr/base/qbittorrent-schedule.yaml`.
