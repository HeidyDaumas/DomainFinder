# Onboarding : première utilisation

But : en deux ou trois minutes, savoir ce que l'utilisateur veut vérifier et
avec quelles sources, l'enregistrer une fois pour toutes, puis reprendre sa
demande. Tout est enregistré dans `~/.config/wordmark-domains/` et vaut pour
toutes les sessions (Claude Code, Codex, serveur MCP de ChatGPT).

## Quand le faire

- `wordmark-domains setup --json` rend `"onboarded": false` : première utilisation ;
- ou l'utilisateur demande de reconfigurer (« ajoute ma clé Dynadot »,
  « change mon budget »). Pour un seul réglage, saute directement à l'étape
  concernée (4 ou 5), sans refaire tout le questionnaire.

Ne refais pas l'onboarding à chaque demande.

## 1. Lire l'état

```bash
wordmark-domains setup --json        # sans terminal : outil MCP setup_status
```

Commande absente : l'outil n'est pas installé. Dis à l'utilisateur de lancer
`./install.sh` à la racine du dépôt wordmark-domains, puis arrête-toi.

À regarder : `api_keys.*.set` (clés déjà là), `browser_fetch.consent`
(`null` = jamais demandé), `preferences` (réglages actuels).

## 2. Expliquer en trois phrases

- Tout marche **sans aucune clé** : disponibilité des domaines (DNS, RDAP),
  détection des domaines en vente, prix du registre (grille Porkbun).
- Deux clés **facultatives** rendent les prix plus sûrs : Dynadot (prix
  registre exact, premium compris, d'un domaine libre) et GoDaddy
  (confirmation officielle d'une vente, prix « acheter maintenant » des
  annonces Afternic).
- Aucune clé ne donne le prix d'une annonce « faire une offre » : il reste à
  demander au vendeur.

## 3. Poser les questions, en une seule fois

Utilise l'outil de questions à choix s'il existe (AskUserQuestion dans Claude
Code), sinon un seul message numéroté. Propose les défauts en premier.

1. **Extensions** : .com et .ai (défaut), .com seul, ou une autre liste.
2. **Budget** : plafond par domaine en vente (défaut 5 000 $) ; budget total
   pour .com + .ai ensemble (aucun par défaut).
3. **Pages de vente protégées** (Afternic/GoDaddy, Atom) : ces sites bloquent
   les robots. L'outil peut lire leur prix en se présentant comme le
   navigateur Chrome. Cela contourne leur protection anti-robot et peut aller
   contre leurs conditions d'utilisation. Accepter, ou refuser : leurs prix
   restent alors « ? ».
4. **Clés d'API à configurer maintenant** : aucune, Dynadot, GoDaddy, ou les
   deux. Ne propose pas une clé déjà définie.

5. **Produit**, en une phrase (facultatif) : sert à écarter les mots qui le
   décrivent.

## 4. Enregistrer les préférences

Une seule commande, valeurs en YAML :

```bash
wordmark-domains setup set 'domains.priority=[com, ai]' \
  domains.max_price_usd.com=5000 domains.max_price_usd.ai=5000 \
  domains.budget_total_usd=null domains.aftermarket.browser_fetch=false
```

Produit, si l'utilisateur en a donné un : `'project.field=logiciel de …'`.

Enregistre toujours `domains.aftermarket.browser_fetch` (true ou false) :
c'est le consentement de l'utilisateur, il ne doit pas être redemandé.

## 5. Les clés d'API

Pour chaque clé choisie, donne les étapes, puis la façon de l'enregistrer.

- **GoDaddy** (5 minutes) : https://developer.godaddy.com/en/personal-access-token,
  se connecter, créer un jeton (il commence par `gd_pat_`).
- **Dynadot** (15 minutes, dont 10 d'attente) : compte dynadot.com, menu
  Tools → API ; déverrouiller l'accès API ; autoriser l'adresse IP que donne
  `wordmark-domains setup --ip` ; copier la Production Key.

Détails, erreurs fréquentes et limites de débit :
`references/api-keys.md`.

**La clé ne doit pas passer par la conversation.** Demande à l'utilisateur de
taper, dans son propre terminal :

```bash
wordmark-domains setup key DYNADOT_API_KEY     # saisie masquée, écrite dans ~/.config/wordmark-domains/.env
```

S'il colle quand même la clé dans la conversation, enregistre-la sans la
répéter (`printf '%s\n' '<clé>' | wordmark-domains setup key NOM`). Rappelle-lui
ensuite de la régénérer une fois le travail fini, puisqu'elle figure
désormais dans l'historique. N'écris jamais une clé ailleurs que dans ce
`.env` : ni rapport, ni CSV, ni mémoire.

Vérifie ensuite :

```bash
wordmark-domains apis
```

`OK` : la source marche. `ABSENT` : pas de clé. `KO` : la raison est affichée.
Dynadot dit « invalid key » pendant les 10 minutes de propagation, ou si l'IP
n'est pas autorisée. Dans ce cas, continue sans et propose de revérifier plus
tard.

## 6. Terminer

```bash
wordmark-domains setup done
```

Résume en trois lignes : extensions et budget, sources de prix actives,
choix sur les pages protégées. Reprends ensuite la demande de départ. S'il
n'y avait pas encore de thème, demande-le.

## Sans terminal (ChatGPT, outils MCP)

`setup_status` donne l'état de la machine qui fait tourner le serveur. Les
préférences passent en paramètres des outils (`tlds`, `max_price_usd`,
`budget_total_usd`). Les clés et le consentement se règlent sur cette
machine, avec les commandes ci-dessus, puis il faut redémarrer le serveur.
Ne demande jamais une clé d'API dans ChatGPT.
