# ConsumeSafe : pipeline DevSecOps augmenté par l'IA sur Kubernetes léger

![Pipeline](https://github.com/FatmaDaldoul/consumesafe/actions/workflows/devsecops.yml/badge.svg)

ConsumeSafe est une application web qui indique si un produit (nom, marque ou code-barres) figure dans des listes de boycott liées au conflit israélo-palestinien, avec la source, la raison et des pistes d'alternatives tunisiennes.

Le vrai sujet du projet est la **chaîne qui l'entoure** : un pipeline qui teste, sécurise, construit et signe l'image, un cluster Kubernetes local qui refuse tout ce qui n'est pas signé, une supervision, une détection d'intrusion et une assistance par IA locale. Tout est open source et gratuit, et tourne sur un PC.

## Sommaire

1. [Architecture](#architecture)
2. [Outils utilisés](#outils-utilisés)
3. [Structure du dépôt](#structure-du-dépôt)
4. [Prérequis](#prérequis)
5. [Installation pas à pas](#installation-pas-à-pas)
6. [Démonstration de la sécurité](#démonstration-de-la-sécurité)
7. [Le pipeline en détail](#le-pipeline-en-détail)
8. [Choix, limites et honnêteté](#choix-limites-et-honnêteté)
9. [Sources des données](#sources-des-données)

## Architecture

```mermaid
flowchart LR
    A[Code sur GitHub] --> B[Pipeline GitHub Actions]
    B --> B1[Tests pytest]
    B --> B2[Secrets Gitleaks]
    B --> B3[Code Semgrep]
    B --> B4[Dépendances pip-audit]
    B1 & B2 & B3 & B4 --> C[Image Docker + scan Trivy + SBOM]
    C --> D[Signature Cosign keyless]
    D --> E[(ghcr.io)]
    E --> F[Cluster k3d]
    F --> G[Kyverno : image signée obligatoire, pas de pod privilégié]
    F --> H[NetworkPolicies : deny-all]
    F --> I[Prometheus + Grafana]
    F --> J[Falco : détection à l'exécution]
    F --> K[Kubescape : audit NSA/CISA]
    F --> L[K8sGPT + Ollama : diagnostic expliqué]
    B -.-> M[Job Triage IA : Ollama sur le runner, commentaire sur la pull request]
```

Le principe est le **shift-left** : les contrôles passent le plus tôt possible, et si l'un échoue, rien n'est publié. Une fois dans le cluster, plusieurs couches se complètent :

| Question | Couche qui répond |
|---|---|
| Qui a fabriqué cette image ? | Signature Cosign + vérification Kyverno |
| Que le pod a-t-il le droit de faire ? | Politique Kyverno (pas de conteneur privilégié) |
| Qui peut lui parler ? | NetworkPolicies (deny-all) |
| La configuration est-elle conforme ? | Kubescape (NSA/CISA) |
| Que se passe-t-il pendant l'exécution ? | Falco, Prometheus, Grafana |
| Comment comprendre un incident ? | K8sGPT + modèle local |

## Outils utilisés

| Domaine | Outil | Rôle |
|---|---|---|
| Application | Python, Flask, gunicorn | Serveur web de production |
| CI | GitHub Actions | Exécute le pipeline à chaque `push` |
| Tests | pytest | 12 tests automatiques |
| Secrets | Gitleaks | Cherche mots de passe et clés oubliés |
| SAST | Semgrep | Analyse du code et du workflow |
| SCA | pip-audit | Dépendances Python vulnérables |
| Image | Docker, Trivy, Syft | Construction, scan, liste des composants (SBOM) |
| Supply chain | Cosign (keyless), Rekor | Signature et journal public des signatures |
| Registre | ghcr.io | Stockage des images |
| Cluster | k3d (k3s), kubectl, Helm | Kubernetes local |
| Politiques | Kyverno | Contrôle d'admission (signature, pods privilégiés) |
| Réseau | NetworkPolicy | Isolation du namespace |
| Audit | Kubescape | Conformité NSA/CISA |
| Supervision | Prometheus, Grafana | Métriques et tableaux de bord |
| Détection | Falco (eBPF) | Alertes à l'exécution |
| IA locale | Ollama (`llama3.2:3b`), K8sGPT | Diagnostic et tri des alertes |

## Structure du dépôt

```
consumesafe-repo/
  app.py                       Application Flask (recherche, API, route /sante)
  produits.json                Liste principale (BDS, AGEM, AFPS, marques locales)
  base_onu.json                208 entreprises de la base de données de l'ONU
  templates/index.html         Page web
  requirements.txt             Dépendances (flask, gunicorn)
  Dockerfile                   Image durcie : non-root, gunicorn
  test_app.py                  12 tests automatiques
  triage_ia.py                 Tri des rapports Trivy/Semgrep avec un modèle local
  rapport-kubescape.html       Rapport d'audit Kubescape (framework NSA)
  .github/workflows/
    devsecops.yml              Le pipeline
  k8s/
    consumesafe.yaml           Namespace, Deployment (2 pods), Service
    policy-signature.yaml      Kyverno : image signée obligatoire
    policy-privileged.yaml     Kyverno : pods privilégiés interdits
    networkpolicy.yaml         deny-all + entrée sur le port 5000 uniquement
```

## Prérequis

- Windows 10/11 avec **WSL 2** et **Docker Desktop** démarré
- `kubectl`, `helm`, `k3d`, `git`, `cosign` (facultatif, pour vérifier à la main)
- **Ollama** et **K8sGPT** pour la partie IA
- Environ 8 Go de RAM disponibles pour Docker (la pile Prometheus/Grafana est gourmande)

Les commandes ci-dessous sont en PowerShell. Les chemins relatifs (`k8s/...`) supposent que vous êtes à la racine du dépôt.

## Installation pas à pas

### 1. Lancer l'application seule (Docker)

```powershell
docker build -t consumesafe .
docker run -p 5000:5000 consumesafe
```

Ouvrir http://localhost:5000. La route `/sante` renvoie `{"status":"ok"}`.

### 2. Créer le cluster Kubernetes local

```powershell
k3d cluster create consumesafe
kubectl get nodes
```

Le contexte `kubectl` s'appelle `k3d-consumesafe`.

### 3. Installer Kyverno (le gardien)

```powershell
helm repo add kyverno https://kyverno.github.io/kyverno/
helm repo update
helm install kyverno kyverno/kyverno -n kyverno --create-namespace
kubectl get pods -n kyverno -w
```

Attendre que les 4 pods (admission, background, cleanup, reports) soient `Running`.

> Kyverno 1.20 n'accepte plus l'ancien type `ClusterPolicy`. Les politiques de ce dépôt utilisent les nouveaux types `ImageValidatingPolicy` et `ValidatingPolicy` (groupe `policies.kyverno.io/v1`).

### 4. Déployer l'application et les politiques

```powershell
kubectl apply -f k8s/consumesafe.yaml
kubectl apply -f k8s/policy-signature.yaml
kubectl apply -f k8s/policy-privileged.yaml
kubectl apply -f k8s/networkpolicy.yaml
kubectl get pods -n consumesafe
kubectl get imagevalidatingpolicy,validatingpolicy
```

Kyverno ne contrôle que les **nouveaux** pods : après avoir appliqué la politique de signature, recréer les pods avec `kubectl rollout restart deployment/consumesafe -n consumesafe`.

**Déploiement par digest.** Le manifeste référence l'image par son empreinte (`ghcr.io/fatmadaldoul/consumesafe@sha256:...`) et non par le tag `latest`, qui peut changer sans qu'on le remarque (lors d'un test, les pods tournaient avec un ancien digest alors que `latest` en désignait un autre). À chaque nouvelle version, mettre à jour le digest (il est affiché par `docker buildx imagetools inspect ghcr.io/fatmadaldoul/consumesafe:latest`), puis :

```powershell
kubectl set image deployment/consumesafe consumesafe=ghcr.io/fatmadaldoul/consumesafe@sha256:<digest> -n consumesafe
kubectl rollout status deployment/consumesafe -n consumesafe
```

La politique de signature n'accepte que les images signées (keyless) par le workflow exact `devsecops.yml` de la branche `main` de ce dépôt, avec l'émetteur `https://token.actions.githubusercontent.com`. Si vous reprenez le projet sous un autre compte, **adaptez le champ `subject`** de `k8s/policy-signature.yaml`.

### 5. Supervision : Prometheus et Grafana

```powershell
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm repo update
helm install monitoring prometheus-community/kube-prometheus-stack -n monitoring --create-namespace --set prometheus-node-exporter.hostRootFsMount.enabled=false
kubectl get pods -n monitoring -w
```

Ouvrir Grafana (laisser cette commande tourner) :

```powershell
kubectl port-forward -n monitoring svc/monitoring-grafana 3000:80
```

Aller sur http://localhost:3000, identifiant `admin`. Le mot de passe se lit dans le secret Kubernetes et se copie dans le presse-papiers :

```powershell
$p = kubectl get secret -n monitoring monitoring-grafana -o jsonpath="{.data.admin-password}"
[System.Text.Encoding]::UTF8.GetString([System.Convert]::FromBase64String($p)) | Set-Clipboard
```

Tableau de bord utile : **Kubernetes / Compute Resources / Namespace (Pods)**, namespace `consumesafe`.

### 6. Détection à l'exécution : Falco

```powershell
helm repo add falcosecurity https://falcosecurity.github.io/charts
helm repo update
helm install falco falcosecurity/falco -n falco --create-namespace --set driver.kind=modern_ebpf --set tty=true
kubectl get pods -n falco -w
```

Le pilote `modern_ebpf` évite un module noyau, souvent impossible sous WSL. Des avertissements `libbpf: failed to determine tracepoint` apparaissent au démarrage : ils sont attendus sous WSL, la détection fonctionne.

### 7. Audit de conformité : Kubescape

```powershell
iwr -useb https://raw.githubusercontent.com/kubescape/kubescape/master/install.ps1 | iex
kubescape scan framework nsa --include-namespaces consumesafe
kubescape scan framework nsa --include-namespaces consumesafe --format html --output rapport-kubescape.html
```

### 8. IA locale : Ollama, K8sGPT et tri des alertes

```powershell
ollama pull llama3.2:3b

# K8sGPT relié à Ollama
k8sgpt auth add --backend ollama --model llama3.2:3b --baseurl http://localhost:11434
k8sgpt auth default --provider ollama
k8sgpt analyze --explain --namespace consumesafe

# Tri des alertes d'un scan Trivy
docker run --rm aquasec/trivy:latest image --format json --severity HIGH,CRITICAL ghcr.io/fatmadaldoul/consumesafe:latest > trivy.json
python triage_ia.py trivy.json
```

`triage_ia.py` calcule en Python tout ce qui est déterministe (gravité, correctif disponible ou non, regroupement par identifiant) et ne demande au modèle que de rédiger un court résumé. Cela évite qu'un petit modèle se contredise sur la liste des alertes. Le script refuse toute adresse autre que `http://localhost` ou `http://127.0.0.1` (le pipeline l'exige : voir plus bas). Le même script tourne dans le pipeline, dans le job `Triage IA (Ollama)`.

## Démonstration de la sécurité

Chaque ligne est un test réel avec le résultat attendu.

| Ce qu'on montre | Commande | Résultat attendu |
|---|---|---|
| Une image non signée est refusée | `kubectl run test -n consumesafe --image=nginx` | `denied the request ... no signatures found` |
| Un pod privilégié est refusé | `kubectl run priv -n consumesafe --image=ghcr.io/fatmadaldoul/consumesafe:latest --privileged` | `Les conteneurs privilegies sont interdits.` |
| L'image signée est acceptée, figée sur son empreinte | `kubectl rollout restart deployment/consumesafe -n consumesafe` puis `kubectl describe pod -n consumesafe -l app=consumesafe` | Pod `Running`, image `...@sha256:...` |
| Le pod est isolé du réseau | `kubectl exec -n consumesafe deploy/consumesafe -- python -c "import urllib.request as u; print(u.urlopen('http://example.com', timeout=3).status)"` | `Temporary failure in name resolution` (sans la politique : `200`) |
| Le service reste joignable | `kubectl run tmp --rm -it --restart=Never --image=busybox -n default -- wget -qO- -T 3 http://consumesafe.consumesafe:80/sante` | `{"status":"ok"}` |
| Une intrusion est détectée | `kubectl exec -it -n consumesafe deploy/consumesafe -- sh` puis `kubectl logs -n falco -l app.kubernetes.io/name=falco -c falco --tail=20` | `A shell was spawned in a container with an attached terminal` |
| L'IA commente une pull request | Ouvrir une pull request vers `main` | Job `Triage IA (Ollama)` vert et commentaire « Triage IA de securite » dans la PR |
| L'IA explique un incident | `kubectl run pod-casse --image=image-qui-n-existe-pas:v1` puis `k8sgpt analyze --explain --namespace default` | Erreur de téléchargement d'image expliquée, avec une piste de correction |

Pour nettoyer : `kubectl delete pod pod-casse`.

<!--
Captures à ajouter dans docs/img/ puis à décommenter :
![Refus de l'image non signée](docs/img/kyverno-refus.png)
![Pipeline vert](docs/img/pipeline.png)
![Tableau de bord Grafana](docs/img/grafana.png)
![Alerte Falco](docs/img/falco.png)
![Rapport Kubescape](docs/img/kubescape.png)
![K8sGPT](docs/img/k8sgpt.png)
-->

## Le pipeline en détail

Fichier : `.github/workflows/devsecops.yml`, déclenché à chaque `push`.

| Job | Outil | Ce qu'il vérifie |
|---|---|---|
| Tests | pytest | Les 12 tests de l'application |
| Secrets | Gitleaks | Aucun mot de passe ni clé dans le code |
| Code | Semgrep (`semgrep scan --config auto --error`) | Failles dans le code et le workflow ; tout résultat bloquant fait échouer le job |
| Dépendances | pip-audit | Bibliothèques Python avec vulnérabilités connues |
| Image | Docker, Trivy, Syft | Construction, scan de vulnérabilités, SBOM |
| Publication et signature | Cosign (keyless) | Signe l'image publiée sur ghcr.io |
| Triage IA (consultatif) | Ollama (`llama3.2:1b`) + `triage_ia.py` | Résume les rapports Trivy et Semgrep ; commente la pull request |

Les quatre premiers jobs (tests, secrets, code, dépendances) s'exécutent en parallèle ; le job Image ne démarre que s'ils réussissent tous, et la publication avec signature ne démarre qu'après le job Image. Le job **Triage IA** est indépendant et consultatif (`continue-on-error`) : il ne bloque ni l'image ni la publication. Le job Image échoue sur toute vulnérabilité **CRITICAL** pour laquelle un correctif existe (`severity: CRITICAL`, `ignore-unfixed: true`, `exit-code: 1`) ; les alertes HIGH et celles sans correctif sont signalées mais ne bloquent pas. Les actions GitHub sont **épinglées par hash de commit** (par exemple `actions/checkout@11d5960a...`) pour limiter le risque d'attaque sur la chaîne d'approvisionnement.

La signature est **keyless** : aucune clé à gérer, l'identité du workflow GitHub est attestée par un certificat et enregistrée dans le journal public Rekor. Vérification à la main :

```powershell
cosign verify ghcr.io/fatmadaldoul/consumesafe:latest `
  --certificate-identity "https://github.com/FatmaDaldoul/consumesafe/.github/workflows/devsecops.yml@refs/heads/main" `
  --certificate-oidc-issuer "https://token.actions.githubusercontent.com"
```

**Exemple de contrôle qui a joué son rôle.** L'ajout de `triage_ia.py` a fait échouer le job Semgrep (règle `python.lang.security.audit.dynamic-urllib-use-detected` : une URL dynamique pouvait viser `file://`). La publication a été bloquée automatiquement. Correction : validation stricte de l'adresse (`http://localhost` ou `http://127.0.0.1` uniquement) et exception `nosemgrep` documentée sur l'appel concerné. Le pipeline est ensuite repassé au vert.

## Choix, limites et honnêteté

- **Image de base.** `python:3.12-slim`, avec un utilisateur non-root. Les scans Trivy remontent des alertes sur des paquets Debian de l'image de base (par exemple `util-linux`, `dpkg`), dont certaines sans correctif publié. Elles se traitent en reconstruisant régulièrement l'image ; une image distroless réduirait nettement la surface.
- **SCA.** `pip-audit` est utilisé à la place d'OWASP Dependency-Check : il est spécialisé Python et plus rapide dans le pipeline.
- **Kubescape : 80,22 %.** Tous les contrôles qui dépendent de l'application passent. Les 2 échecs concernent le groupe RBAC natif `system:masters` (risque accepté), et 5 contrôles d'infrastructure (Kubelet, chiffrement etcd, journaux d'audit, PSP) ne sont pas évaluables sur k3d.
- **Falco sous WSL.** Les points de trace du noyau WSL sont incomplets ; la détection fonctionne, mais une protection contre certains contournements (TOCTOU) est réduite.
- **IA : locale et non décisionnelle.** Le modèle `llama3.2:3b` est petit : il peut se tromper (par exemple classer comme « faux positif » une alerte sans correctif). Son usage est donc cadré : les listes sont calculées par le script, le modèle ne rédige qu'un résumé, et tout résultat est à relire par un humain. K8sGPT signale aussi des faux positifs (par exemple le ConfigMap `kube-root-ca.crt`, créé automatiquement par Kubernetes).
- **IA dans le pipeline.** Un Ollama installé sur le PC n'est pas joignable depuis un runner GitHub : le job `Triage IA` démarre donc son propre Ollama dans un conteneur, avec un très petit modèle (`llama3.2:1b`). Le premier essai a produit un résumé qui inventait la nature des vulnérabilités (« SQL injection », « statut de file d'erreur ») ; le modèle ne reçoit désormais que des comptes (gravité, corrigeable ou non) et ne voit plus les noms de paquets. Ses résumés restent modestes, les listes détaillées étant calculées par le script. L'image `ollama/ollama:latest` n'est pas épinglée par digest.
- **Un seul build ?** Le job de publication reconstruit l'image au lieu de pousser celle qui a été scannée par Trivy ; construire une seule fois serait plus rigoureux.
- **Commentaires de PR.** Chaque exécution ajoute un nouveau commentaire à la pull request (pas de mise à jour du précédent).
- **Politiques limitées à `consumesafe`.** Kyverno et les NetworkPolicies ne s'appliquent qu'à ce namespace, pour ne pas bloquer les composants système.
- **Cluster local.** La haute disponibilité de Kyverno (au moins 2 réplicas) et la gestion de secrets ne sont pas traitées.

## Sources des données

Il n'existe **pas de liste officielle unique de boycott**. L'application s'appuie sur :

- les catégories du mouvement BDS ;
- la liste de l'AGEM (association étudiante québécoise) ;
- celle de l'AFPS (France Palestine Solidarité) ;
- des campagnes populaires ;
- la base de données de l'ONU : 208 entreprises actives dans les colonies israéliennes (annexe du rapport du Haut-Commissariat aux droits de l'homme, mise à jour du 25 septembre 2026). C'est un **recensement**, pas un appel au boycott.

Chaque fiche indique sa source. Certaines marques locales sont signalées « à nuancer » (par exemple Saïda, qui fabrique LU, Prince et TUC sous licence Mondelez) ; une seule alternative tunisienne est « vérifiée » (Viva, SNBG), les autres sont des pistes à vérifier. Une campagne terminée est indiquée comme telle (Puma).
