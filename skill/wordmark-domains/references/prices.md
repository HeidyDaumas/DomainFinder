# D'où viennent les prix, et comment les lire

## Les trois cas d'un domaine

| État | Comment on le sait | Prix |
|---|---|---|
| **libre** (`REGISTRABLE`) | DNS sans serveurs de noms, puis RDAP 404 ; confirmé par Dynadot / GoDaddy si une clé est là | grille Porkbun ou prix registrar exact (Dynadot, GoDaddy). Le .ai se prend pour deux ans minimum : le coût affiché couvre les deux ans |
| **en vente** (`EN_VENTE`) | serveurs de noms d'une place de marché (Afternic, Atom, Spaceship), redirection vers une page de vente, texte « is for sale »…, ou `inventory: PREMIUM` chez GoDaddy | lu sur la page de vente (voir ci-dessous) ; `?` si la page ne le montre pas |
| **pris** (`PRIS`) | serveurs de noms d'un site réel, aucun indice de vente | aucun ; « pas d'indice » ne veut pas dire « invendable » |

## Prix de revente : nature du chiffre (`price_kind`)

| `price_kind` | Source | Sens | Compte comme acquérable ? |
|---|---|---|---|
| `buy_now` | API GoDaddy (frais `ONE_TIME_PREMIUM_DOMAIN_PURCHASE`, source officielle, prioritaire), lander Afternic avec `buyNowEnabled`, Atom, Spaceship avec prix, asdf.ai « Buy now » | prix d'achat immédiat | oui, sous le plafond |
| `listing` | JSON-LD ou balise `og:price` d'une page de vente | prix affiché | oui, sous le plafond |
| `floor` | lander Afternic « demande de prix » (`minPrice`), Spaceship « make an offer » (`minOfferPrice`) | **offre minimale** du vendeur : le prix réel sera au-dessus, il faut le demander | **non** → `GO_COND` « plancher X $ sous le plafond : à négocier » |
| `registry` | Porkbun, Dynadot, GoDaddy | prix d'enregistrement | oui |

Un plancher au-dessus du plafond ferme la porte tout de suite ; un plancher
sous le plafond veut dire « demander le prix » (lander Afternic : « Get a
price in 24 hours »), c'est une étape humaine.

## Comment les pages sont lues

Afternic/GoDaddy (`forsale.godaddy.com`) et Atom refusent les clients HTTP
ordinaires et Chrome headless (403, Akamai). L'outil les relit avec une
empreinte TLS de navigateur (`curl_cffi`, `Net.request_browser`) : une
requête par domaine, limiteur par hôte (Atom : 3 s, sinon 429), même cache
que le reste. **C'est un contournement de protection anti-robot : à valider
avec l'utilisateur au regard des conditions d'utilisation de ces sites.** La
voie officielle : l'API GoDaddy donne le prix d'achat immédiat des listings
Afternic achetables chez GoDaddy (la majorité des « Buy now » Afternic) ;
pour le reste (demande de prix, Atom, Spaceship) elle confirme au mieux la
vente, et Dynadot ne confirme que libre / pris.

Places de marché sans prix lisible (« inquire », « request price ») :
NameBrokers, DNX, MediaOptions, 4.cn… Le prix reste `?` → `GO_COND`.

## Le budget dans le classement

`domains.max_price_usd` plafonne chaque extension ; `domains.budget_total_usd`
plafonne .com + .ai ensemble (si la somme dépasse, le .ai est écarté et le
.com gardé). Le classement met devant les mots dont le .com **et** le .ai
sont acquérables, puis trie par coût total croissant. Un prix inconnu passe
en dernier.

## Mode « prix d'abord »

Quand le budget est la contrainte dure (ex. 20 000 $ pour .com + .ai), les
mots courants sont presque tous hors budget : les .com observés vont de
100 000 $ à plusieurs millions, les .ai de 20 000 $ à 1 M$. Il faut alors :

1. élargir le lot vers des mots **plus rares** (Zipf 1,5 à 3,0), des formes
   latines ou grecques, des composés courts — `--no-zipf` pour désactiver le
   filtre de fréquence ;
2. lancer la recherche avec le budget (`--budget-total`, `--max-price`) ;
3. ne garder pour la vérification de marques (par un conseil) que les noms
   dont un .com ou un .ai est libre ou achetable sous le budget.
