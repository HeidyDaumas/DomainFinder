# Générer de bons mots candidats

L'outil vérifie et trie, il n'invente rien. La qualité de la shortlist
dépend donc entièrement de la liste que tu lui donnes.

## Ce qu'est un bon candidat

Un mot qu'un anglophone reconnaît tout de suite, qui fait image et qui reste
rare dans le vocabulaire des marques tech. Il se prononce sans hésitation en
anglais comme en français, et s'écrit comme il se dit.

| Bon | Pourquoi | Mauvais | Pourquoi |
|---|---|---|---|
| anvil | concret, imagé, connu | smart | trop fréquent, élogieux |
| quench | verbe vif, rare en tech | light | trop fréquent, déposé partout |
| molten | adjectif fort, sonore | nexus | usé par la tech |
| ember | court, chaleureux | tinder | homonyme d'une marque mondiale connue |
| furrow | rural, imagé | slag | sens péjoratif en argot |
| brindle | rare, visuel | thorough | difficile à prononcer pour un francophone |

Un bon candidat n'a pas forcément ses domaines libres : la plupart des mots
anglais courants ont déjà leur .com, et souvent leur .ai, enregistrés ou en
revente. C'est pour cela qu'il faut une centaine de mots, et viser la zone
de fréquence où les domaines restent abordables (ci-dessous).

## Fréquence d'usage (Zipf)

L'outil mesure la fréquence de chaque mot avec `wordfreq`, sur une échelle
de 1 à 7. Il garde la zone de 2,5 à 4,5 :

- moins de 2,5 : mot peu connu (« tuyere », « bloomery ») ;
- 2,5 à 3,5 : connu, peu courant, la meilleure zone (anvil 3,0 ; quench 2,9 ;
  ember 3,0 ; molten 3,3) ;
- 3,5 à 4,5 : courant (temper 3,8 ; swift 4,2) : le .com coûtera cher ;
- plus de 4,5 : très courant (smart 4,8), rejeté.

Vise surtout la zone 2,5–3,5 : c'est là que les marques et les domaines
encore libres sont les moins rares.

## Répartition et forme

- Environ 45 % de noms, 30 % de verbes, 25 % d'adjectifs. Un mot qui est à la
  fois nom et verbe s'écrit `noun,verb`.
- 4 à 9 lettres, un seul mot, en minuscules, lettres a à z seulement.
- Forme de base : singulier pour les noms, infinitif sans « to » pour les
  verbes.
- Couvre tout le thème : objets, gestes, matières, lieux, qualités. Évite
  trente variantes d'un même objet.

## À éviter

- **Élogieux** : `swift`, `prime`, `pure`, `bright`, `keen`, `sharp`… Ils
  sont descriptifs pour n'importe quel produit, donc refusés à
  l'enregistrement.
- **Usés par la tech** : `atlas`, `nova`, `nexus`, `apex`, `pulse`, `spark`,
  `forge`, `beacon`, `summit`, `orbit`, `zenith`, `quantum`…
- **Sens négatif ou gênant** en anglais, en français, en espagnol ou en
  allemand (mort, échec, argot sexuel, insulte).
- **Homonymes célèbres** : une grande marque mondiale du même nom, même dans
  une autre classe.
- **Orthographe ambiguë à l'oral** : `ph`, `gh` muet, doubles consonnes
  rares.

## Distinctivité (seulement si un produit est donné)

La version lite ne vérifie pas les marques, mais un mot qui décrit le produit
fera une marque refusée plus tard : autant l'écarter dès la génération.

Ajoute les colonnes `distinctiveness` et `distinctiveness_reason` :

| Valeur | Sens | Exemple pour un logiciel de capture de mouvement |
|---|---|---|
| `generic` | le mot nomme le produit | `motion`, `sensor` |
| `descriptive` | il décrit sa fonction ou une qualité | `track`, `grasp`, `nimble` |
| `suggestive` | il l'évoque sans le décrire | `quill` (geste précis) |
| `arbitrary` | aucun lien | `anvil` |
| `unknown` | tu hésites | — |

Dans le doute, mets `unknown` plutôt que `arbitrary` : la frontière entre
évocateur et descriptif est un jugement de conseil. L'outil élimine les
`generic` et plafonne les `descriptive` à `WATCH`.

## Exemple de fichier

```csv
word,pos,gloss
anvil,noun,enclume
quench,verb,tremper (l'acier) ; étancher
molten,adjective,en fusion
ember,noun,braise
temper,"noun,verb",trempe ; tremper
bellows,noun,soufflet de forge
```
