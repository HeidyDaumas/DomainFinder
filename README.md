# wordmark-domains

Trouver un nom de marque parmi des mots anglais courants (noms, verbes,
adjectifs) sur un thème, et savoir lesquels ont un **.com** et un **.ai**
achetables, à quel prix.

Pour chaque mot, l'outil vérifie le .com et le .ai :

- **libre** au registre, avec le prix d'enregistrement (le .ai se prend pour
  deux ans minimum) ;
- **en vente** sur le marché secondaire (Afternic/GoDaddy, Atom, Spaceship…),
  avec le prix quand la page l'affiche ;
- **pris**, sans signe de vente.

Il classe ensuite les mots : décision (`GO`, `GO_COND`, `DROP`), puis ceux
dont le .com **et** le .ai sont achetables, puis le prix total, du moins cher
au plus cher. Une interface HTML (`dashboard.html`) permet de filtrer, trier
et noter les noms.

> **Aucune marque n'est vérifiée.** Un domaine libre ne dit rien d'une marque :
> avant d'acheter, faire vérifier la shortlist (INPI, EUIPO, USPTO) par un
> conseil en propriété industrielle.

| Plateforme | Comment il s'utilise |
|---|---|
| Claude Code | skill `wordmark-domains` + commande `wordmark-domains` |
| Codex (CLI, IDE) | même skill (format Agent Skills) + même commande |
| ChatGPT | serveur MCP exposé en HTTPS ([docs/chatgpt.md](docs/chatgpt.md)) |

## Installation

Prérequis : [`uv`](https://docs.astral.sh/uv/) et Python 3.11 ou plus.

```bash
./install.sh            # commande + skill pour Claude Code et Codex
./install.sh --mcp      # en plus : serveur MCP enregistré dans Claude Code
```

- `uv tool install --editable .` met `wordmark-domains` et
  `wordmark-domains-mcp` dans le PATH ;
- le skill est lié dans `~/.claude/skills/` (Claude Code) et
  `~/.agents/skills/` (Codex). Un lien `wordmark-domains` déjà présent est
  remplacé ;
- avec `--mcp` : `claude mcp add --scope user wordmark-domains -- wordmark-domains mcp`.

Codex peut aussi utiliser le serveur MCP, dans `~/.codex/config.toml` :

```toml
[mcp_servers.wordmark-domains]
command = "wordmark-domains"
args = ["mcp"]
```

Désinstaller : `uv tool uninstall wordmark-domains`, puis supprimer les deux
liens `wordmark-domains` des dossiers de skills.

## Onboarding et clés d'API

À la première demande, le skill lance l'onboarding
(`skill/wordmark-domains/references/onboarding.md`). Il demande :
- les extensions à vérifier et le budget ;
- l'accord pour lire les pages de vente protégées ;
- les clés d'API facultatives.

Tout est enregistré **hors du dépôt**, dans `~/.config/wordmark-domains/` :

| Fichier | Contenu |
|---|---|
| `config.yaml` | préférences, fusionnées après les défauts (`--config` et les options passent devant) |
| `.env` | clés d'API, `chmod 600`, chargées sans écraser l'environnement |

**Aucune clé d'API n'est nécessaire, et aucune ne vit dans le dépôt**, pas
même dans un fichier ignoré par git. L'outil refuse d'écrire une clé dans un
dossier qui se trouve dans un dépôt git, et un test vérifie qu'aucun fichier
`.env` ni aucune valeur de clé n'est présent dans le projet. Les clés se
lisent dans l'environnement ou dans `~/.config/wordmark-domains/.env`.

```bash
wordmark-domains setup                   # état : dossier, clés présentes (jamais leur valeur), préférences
wordmark-domains setup set domains.budget_total_usd=20000 domains.aftermarket.browser_fetch=false
wordmark-domains setup key DYNADOT_API_KEY   # saisie masquée, dans ton propre terminal
wordmark-domains setup --ip              # IP publique, à autoriser chez Dynadot
wordmark-domains apis                    # quelles sources de prix marchent
wordmark-domains setup done              # marque l'onboarding comme fait
```

| Clé (facultative) | Apporte |
|---|---|
| `DYNADOT_API_KEY` | prix d'enregistrement exact, premium compris, d'un domaine libre |
| `GODADDY_PAT` | confirmation officielle d'une vente, prix « acheter maintenant » des annonces Afternic |

Étapes détaillées : `skill/wordmark-domains/references/api-keys.md`.

## Utilisation

Avec un agent : « trouve des noms sur le thème de la mer avec le .com et le
.ai dispo ». Le skill génère environ 120 mots, les filtre, lance la recherche
et résume le classement.

À la main :

```bash
wordmark-domains filter --words mots.csv                  # filtres de mots, sans réseau
wordmark-domains search --theme "mer" --words mots.csv    # domaines, prix, classement, interface
wordmark-domains check ember                              # un seul mot, en JSON
wordmark-domains dashboard --run DIR --run DIR --out page.html   # interface sur plusieurs passages
wordmark-domains config                                   # réglages effectifs
```

Pour un agent : `--json` sur `setup`, `filter` et `search` (la progression
part sur la sortie d'erreur, la sortie standard ne contient que le JSON).

Format de `mots.csv` (gabarit : `skill/wordmark-domains/assets/words-template.csv`) :

```csv
word,pos,gloss
anvil,noun,enclume
temper,verb,tremper l'acier
molten,adjective,en fusion
```

Options utiles de `search` : `--tlds com,ai`, `--max-price com=3000`,
`--budget-total 20000` (.com + .ai ensemble ; au-delà, le .ai est écarté),
`--field "logiciel de …"` (écarte les mots qui décrivent le produit),
`--no-filter`, `--limit 20` pour un essai.

Durée : une à deux secondes par mot. Les réponses sont gardées 7 jours en
cache (`~/.cache/wordmark-domains`) : relancer coûte presque rien.

## Ce que produit une recherche

Dans `~/wordmark-domains-runs/<thème>-<date>/` :

| Fichier | Contenu |
|---|---|
| `report.md` | classement, écartés, filtrés, points à vérifier |
| `ranking.csv` | une ligne par mot |
| `words.csv` | les mots reçus, retenus ou filtrés, avec la raison |
| `results.json` | tout, pour un autre outil |
| `dashboard.html` | interface autonome, sans serveur ; étoiles et notes restent dans le navigateur |

## Règles appliquées

**Filtres de mots** (gratuits, avant toute requête) : un seul mot en lettres
a-z, 4 à 9 lettres, nom, verbe ou adjectif, fréquence d'usage (Zipf,
`wordfreq`) entre 2,5 et 4,5. Les adjectifs élogieux (`smart`, `swift`,
`prime`…) sont marqués descriptifs. `--no-filter` désactive tout, sauf les
caractères invalides et les doublons.

**Domaines** : DNS puis RDAP (serveur officiel du registre). Si le domaine
est pris, l'outil cherche un indice de vente : serveurs de noms d'une place de
marché, redirection vers une page de vente ou texte « is for sale »… Les
motifs ont été vérifiés sur des cas réels.

**Prix** :
- grille Porkbun pour un domaine libre, ou Dynadot et GoDaddy si une clé est
  là ;
- prix lu sur la page de vente sinon. Un **plancher** (offre minimale du
  vendeur) n'est jamais compté comme un prix d'achat ;
- les pages Afternic/GoDaddy et Atom bloquent les robots. L'outil peut les
  lire en se présentant comme Chrome (`curl_cffi`). C'est un contournement
  de protection anti-robot, soumis à l'accord donné à l'onboarding
  (`domains.aftermarket.browser_fetch`).

**Décision** :
- `GO` : .com achetable (libre, ou en vente sous le plafond, 5 000 $ par
  défaut) ;
- `GO_COND` : .com en vente sans prix lisible ou avec seulement un plancher,
  ou .com pris mais .ai achetable ;
- `DROP` : ni l'un ni l'autre ;
- un mot descriptif ne dépasse jamais `WATCH`.

Réglages complets : [src/wordmark_domains/defaults.yaml](src/wordmark_domains/defaults.yaml).

## Limites connues

- Un domaine libre peut être « premium » au registre : prix plus élevé,
  invisible dans la grille. Dynadot le donne.
- Pas d'indice de vente ne veut pas dire invendable.
- Aucune API ne donne le prix d'une annonce « faire une offre » : il faut le
  demander au vendeur, et passer par un service d'entiercement pour payer.

## Tests

```bash
uv run --extra dev pytest           # hors ligne, sur des réponses réelles enregistrées
```
