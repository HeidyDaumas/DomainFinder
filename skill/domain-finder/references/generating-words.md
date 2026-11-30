# Generating good candidate words

The tool checks and sorts; it invents nothing. The quality of the shortlist
depends entirely on the list you give it.

## What makes a good candidate

A word an English speaker recognizes at once, that paints a picture, and
that is still rare among tech brands. It is pronounced without hesitation in
English and in French, and spelled the way it sounds.

| Good | Why | Bad | Why |
|---|---|---|---|
| anvil | concrete, vivid, known | smart | too common, laudatory |
| quench | lively verb, rare in tech | light | too common, registered everywhere |
| molten | strong adjective, sonorous | nexus | worn out by tech |
| ember | short, warm | tinder | same name as a famous global brand |
| furrow | rural, vivid | slag | derogatory slang |
| brindle | rare, visual | thorough | hard to pronounce for French speakers |

A good candidate does not necessarily have free domains: most common English
words already have their .com, and often their .ai, registered or up for
resale. That is why you need about a hundred words, and why you should aim
for the frequency range where domains stay affordable (below).

## Usage frequency (Zipf)

The tool measures each word's frequency with `wordfreq`, on a scale from 1
to 7. It keeps the 2.5 to 4.5 range:

- under 2.5: little-known word ("tuyere", "bloomery");
- 2.5 to 3.5: known but uncommon, the best range (anvil 3.0; quench 2.9;
  ember 3.0; molten 3.3);
- 3.5 to 4.5: common (temper 3.8; swift 4.2): the .com will be expensive;
- over 4.5: very common (smart 4.8), rejected.

Aim mostly for 2.5–3.5: that is where free trademarks and domains are least
rare.

## Mix and form

- About 45% nouns, 30% verbs, 25% adjectives. A word that is both a noun and
  a verb is written `noun,verb`.
- 4 to 9 letters, a single word, lowercase, letters a to z only.
- Base form: singular for nouns, infinitive without "to" for verbs.
- Cover the whole theme: objects, actions, materials, places, qualities.
  Avoid thirty variations on the same object.

## To avoid

- **Laudatory**: `swift`, `prime`, `pure`, `bright`, `keen`, `sharp`… They
  are descriptive for any product, so they get refused at registration.
- **Worn out by tech**: `atlas`, `nova`, `nexus`, `apex`, `pulse`, `spark`,
  `forge`, `beacon`, `summit`, `orbit`, `zenith`, `quantum`…
- **Negative or awkward meaning** in English, French, Spanish or German
  (death, failure, sexual slang, insults).
- **Famous namesakes**: a large global brand with the same name, even in
  another field.
- **Spelling that is ambiguous when spoken**: `ph`, silent `gh`, rare double
  consonants.

## Distinctiveness (only if a product is given)

This tool does not check trademarks, but a word that describes the product
will make a trademark that gets refused later: better to drop it at
generation time.

Add the `distinctiveness` and `distinctiveness_reason` columns:

| Value | Meaning | Example for motion-capture software |
|---|---|---|
| `generic` | the word names the product | `motion`, `sensor` |
| `descriptive` | it describes a function or a quality | `track`, `grasp`, `nimble` |
| `suggestive` | it evokes the product without describing it | `quill` (precise gesture) |
| `arbitrary` | no link at all | `anvil` |
| `unknown` | you are unsure | — |

When in doubt, use `unknown` rather than `arbitrary`: the line between
suggestive and descriptive is a call for a trademark attorney. The tool drops
`generic` words and caps `descriptive` ones at `WATCH`.

## Sample file

```csv
word,pos,gloss
anvil,noun,metal block a smith hammers on
quench,verb,cool hot steel; satisfy thirst
molten,adjective,melted by heat
ember,noun,glowing piece of coal
temper,"noun,verb",hardness of steel; harden steel
bellows,noun,device that blows air into a fire
```
