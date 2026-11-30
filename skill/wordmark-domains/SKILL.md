---
name: wordmark-domains
description: "Propose une centaine de noms tirés de mots anglais courants (noms, verbes, adjectifs) sur n'importe quel thème, vérifie pour chacun le .com et le .ai (libre au registre, en vente sur le marché secondaire, prix), classe du moins cher au plus cher et ouvre une interface HTML pour consulter les résultats. Ne vérifie AUCUNE marque. Utilise ce skill quand l'utilisateur veut des idées de nom avec des domaines disponibles, demande si mot.com ou mot.ai est libre ou à vendre et à quel prix, ou veut une shortlist de domaines dans un budget. Exemples : « trouve des noms sur le thème de la mer avec le .com et le .ai dispo », « quels mots sur l'astronomie ont un .com à moins de 3 000 $ ? », « combien coûte ember.ai ? »."
---

# wordmark-domains

Tu proposes environ cent noms tirés de mots anglais courants sur un thème.
La commande `wordmark-domains` vérifie leurs domaines et leurs prix, puis les
classe. Ton travail : bien choisir les mots, lancer la recherche, puis
montrer le résultat honnêtement, interface comprise. **Aucune marque n'est
vérifiée** : rappelle-le à chaque restitution. Si l'utilisateur parle de
dépôt de marque, dis-lui que ce skill ne le couvre pas.

## 0. Première utilisation : onboarding

Lance `wordmark-domains setup --json` (sans terminal : outil MCP
`setup_status`). Si `onboarded` vaut `false`, ou si l'utilisateur demande de
reconfigurer, suis `references/onboarding.md` : extensions, budget, accord
pour les pages de vente protégées, clés d'API facultatives. Puis reprends sa
demande. Si l'onboarding est déjà fait, passe à la suite sans rien
redemander.

## 1. Ce qu'il te faut

- **Thème** (obligatoire) : un champ sémantique, ex. « forge », « mer ».
- **Budget** (facultatif) : plafond par domaine (`--max-price com=3000`) ou
  total .com + .ai (`--budget-total 20000`). Défaut : celui de l'onboarding,
  sinon 5 000 $ par domaine.
- **Extensions** : celles de l'onboarding, sinon .com et .ai (`--tlds com,ai`).
- **Produit** (facultatif) : ce que fera la marque (`--field`). Il sert à
  écarter les mots qui le décrivent.

Les réglages de l'onboarding s'appliquent d'office ; une précision donnée
dans la demande les remplace pour cette recherche, via les options. Ne pose
pas de question si le thème est clair : lance-toi.

## 2. Vérifier que l'outil est là

- En terminal (Claude Code, Codex) : `wordmark-domains --help`. Sinon, dis à
  l'utilisateur de lancer `./install.sh` à la racine du dépôt
  wordmark-domains, puis arrête-toi.
- Sans terminal (ChatGPT) : outils MCP `setup_status`, `filter_words`,
  `start_domain_search`, `get_screening`, `check_word` (section 7).

Pour un seul domaine (« combien coûte ember.ai ? ») : `wordmark-domains check
ember`, ou l'outil MCP `check_word`. Saute alors les étapes 3 à 5.

## 3. Générer les mots

Écris environ **120 candidats** dans un CSV (`word,pos,gloss`, gabarit :
`assets/words-template.csv`). Lis `references/generating-words.md` avant la
première génération. L'essentiel :

- un seul mot anglais, 4 à 9 lettres, en minuscules ;
- noms, verbes et adjectifs, dans un rapport proche de 45 / 30 / 25 ;
- des mots connus sans être banals : fréquence Zipf de 2,5 à 3,5 de
  préférence. Plus un mot est courant, plus son .com coûte cher ;
- pas de sens négatif en anglais ni en français, pas de mot élogieux, pas de
  mot usé par la tech.

**Budget serré** (moins de 20 000 $ pour .com + .ai) : les mots courants sont
presque tous hors budget. Vise plus rare (Zipf 1,5 à 3,0), ajoute des formes
latines ou grecques, et lance la recherche avec `--no-zipf`.

## 4. Filtrer puis lancer

```bash
wordmark-domains filter --words mots.csv --json      # gratuit, sans réseau
```

Remplace les mots rejetés (champ `rejected`) par d'autres mots du même thème,
deux tours au plus, puis :

```bash
wordmark-domains search --theme "<thème>" --words mots.csv --json \
  [--budget-total 20000] [--max-price com=5000] [--tlds com,ai]
```

Avec `--json`, la sortie standard ne contient que le résumé : `output_dir`,
`dashboard`, `report`, `counts`, `ranking` (les premiers mots avec l'état, le
coût, la nature du prix et la place de marché de chaque domaine). La
progression part sur la sortie d'erreur. Compte une à deux secondes par mot.
Les réponses restent 7 jours en cache : une relance est quasi instantanée.

## 5. Ouvrir l'interface

`dashboard.html` est une page autonome, sans serveur : ouvre-la (`open
<chemin>` sur macOS) ou donne son chemin. Pour réunir plusieurs recherches :

```bash
wordmark-domains dashboard --run <dir1> --run <dir2> --out shortlist.html
```

## 6. Restituer

1. **Le classement** : les 10 à 15 premiers mots dans un tableau (mot,
   nature, décision, .com, .ai, coût total), chiffres repris du résumé JSON.
2. **Le bilan** : mots reçus, filtrés, classés, écartés. Que la plupart des
   .com soient pris ou très chers est normal : dis-le simplement.
3. **Les prix, à lire avec prudence** :
   - « libre » = prix registre standard, un tarif premium reste possible ;
     le .ai se prend pour deux ans minimum, le coût affiché les couvre ;
   - « en vente » avec un prix d'achat = prix affiché, pas garanti : passer
     par un service d'entiercement (escrow) ;
   - **« plancher »** (`price_kind = floor`) = offre minimale du vendeur, le
     vrai prix sera au-dessus. Jamais compté comme achetable ;
   - « ? » = prix à demander au vendeur.
4. **Ce qui n'a pas été vérifié** : les marques. Recommande de faire vérifier
   la shortlist (INPI, EUIPO, USPTO) par un conseil avant tout achat.
5. Le chemin de `dashboard.html`.

Ne dis jamais qu'un nom est « disponible » sans préciser : « .com libre au
registre », « .ai en vente à X $ ». Un domaine libre ne dit rien d'une
marque.

## 7. Sans terminal : outils MCP (ChatGPT)

1. `setup_status` à la première utilisation (étape 0).
2. `filter_words(words=[{word, pos, gloss}, …])` : remplace les mots rejetés.
3. `start_domain_search(theme, words, tlds?, max_price_usd?, budget_total_usd?, field?)`
   rend un `job_id` et une durée estimée.
4. `get_screening(job_id)` toutes les 30 secondes jusqu'à `status = "done"`.
   Tu obtiens `ranking`, `report_markdown` et le chemin `dashboard`.
   Restitue comme à la section 6.

## Ce que l'outil décide

- `GO` : .com achetable (libre, ou en vente sous le plafond avec un vrai prix).
- `GO_COND` : .com en vente sans prix lisible ou seulement un plancher, ou .com
  pris mais .ai achetable.
- `WATCH` : mot qui décrit le produit (si `--field` est donné).
- `DROP` : ni .com ni .ai achetables.
- `PENDING` : une source n'a pas répondu ; relancer plus tard.

Le classement met devant les mots dont le .com **et** le .ai sont achetables,
puis trie par coût total croissant. Réglages : `wordmark-domains config`.

## Références

- `references/onboarding.md` : première utilisation, questions, clés, accord.
- `references/generating-words.md` : choisir de bons mots.
- `references/prices.md` : d'où viennent les prix, prix d'achat ou plancher.
- `references/api-keys.md` : activer Dynadot et GoDaddy, sécurité des clés.
