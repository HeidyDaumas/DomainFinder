# Clés d'API : ce qu'elles apportent, comment les activer

Aucune clé n'est obligatoire. Sans clé, l'outil lit la grille Porkbun (prix
registre par extension) et les pages de vente (prix de revente). Les clés
ajoutent des **confirmations officielles**, des prix registre exacts et,
pour GoDaddy, le prix d'achat immédiat des listings Afternic achetables chez
GoDaddy. Aucune API ne donne le prix d'un listing « demande de prix » ni
d'une vente hébergée ailleurs (Atom, Spaceship, Sedo…).

Vérifier l'état des sources : `wordmark-domains apis`.
La commande affiche aussi l'adresse IP publique vue par les API.

| Variable | Source | Ce qu'elle apporte | Ce qu'elle ne donne pas |
|---|---|---|---|
| — | Porkbun `/pricing/get` | grille registre par extension (sans clé) | .fr absent, pas de premium par domaine |
| `GODADDY_PAT` | GoDaddy Domains API v3 | libre / pris ; prix registre et premium d'un domaine libre ; **prix d'achat immédiat** d'un listing Afternic achetable chez GoDaddy (`available: true, inventory: PREMIUM`, frais `ONE_TIME_PREMIUM_DOMAIN_PURCHASE`) ; `available: false, inventory: PREMIUM` = en vente mais sans achat direct | prix des listings « demande de prix » / offre libre (`registration-quotes` refuse : `UNSUPPORTED_AFTERMARKET_DOMAIN`) ; ventes hors réseau GoDaddy |
| `DYNADOT_API_KEY` | Dynadot API v3 | libre / pris ; prix d'enregistrement et de renouvellement exacts, drapeau premium | prix de revente (un domaine pris renvoie seulement `Available: no`) |
| `TLDSPY_API_KEY` | TLDSpy | grille de 45 registrars, dont .fr (intégration non écrite) | tout le marché secondaire |

Les variables se lisent dans l'environnement ou dans
`~/.config/wordmark-domains/.env`, rempli par `wordmark-domains setup key NOM`
(saisie masquée). Jamais dans le dossier du projet : l'outil refuse d'écrire
une clé dans un dépôt git, même dans un fichier ignoré.

## GoDaddy — Personal Access Token (5 minutes)

1. Se connecter sur https://developer.godaddy.com/en/personal-access-token
   (compte GoDaddy ordinaire ; redirige vers la connexion GoDaddy).
2. Créer un jeton (« API Tokens »), le copier : il commence par `gd_pat_`.
3. `wordmark-domains setup key GODADDY_PAT` et coller le jeton (saisie masquée).
4. Vérifier : `wordmark-domains apis` → ligne GoDaddy `OK`.

Observé le 2026-11-30 : HTTP 429 au-delà d'environ une requête par seconde
(l'outil espace ses appels de 1,5 s). Deux réponses pour un domaine du réseau
Afternic : `available: true, inventory: PREMIUM` avec `prices[0].fees[]` =
prix d'achat immédiat (ex. nuncio.com : frais 4 999 $ + enregistrement
22,99 $) ; ou `available: false, inventory: PREMIUM` sans prix = vente sans
achat direct (demande de prix, offre).

## Dynadot — clé API v3 (15 minutes, dont 10 de propagation)

1. Créer un compte sur dynadot.com, puis menu **Tools → API**
   (`https://www.dynadot.com/account/domain/setting/api.html`).
2. Cliquer le lien de **déverrouillage** de l'accès API sur cette page.
3. Saisir l'**adresse IP** de la machine qui appellera l'API (celle qu'affiche
   `wordmark-domains apis`), puis « Set IP Address ». CIDR accepté.
4. Copier la **Production Key** (commune aux API Legacy v3 et RESTful v2).
   La **Secret Key** ne sert qu'à signer l'API RESTful : inutile ici.
5. `wordmark-domains setup key DYNADOT_API_KEY`, coller la clé, attendre **10 minutes**.
6. Vérifier : `wordmark-domains apis`. « invalid key » = étape 2 ou 3
   manquante, ou propagation en cours.

Compte « regular » : un domaine par appel, 60 appels par minute. Comme la clé
voyage dans l'URL, l'outil ne met pas ces réponses en cache.

## Porkbun — `checkDomain` (optionnel)

Clés sur https://porkbun.com/account/api (`PORKBUN_API_KEY`,
`PORKBUN_SECRET_KEY`). Donne la disponibilité et le prix réel, premium
compris, d'un domaine libre. Non branché dans l'outil à ce jour : Dynadot et
GoDaddy couvrent le besoin.

## Sécurité

- Les clés ne vont que dans `~/.config/wordmark-domains/.env`, hors de tout
  dépôt, jamais dans un prompt ni dans un rapport. Une clé collée dans une conversation est à **révoquer et
  régénérer** une fois le travail fini.
- Les réponses GoDaddy sont mises en cache sans l'en-tête d'autorisation ; les
  réponses Dynadot ne sont pas mises en cache du tout.
