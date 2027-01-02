# Review checklist: Français (`fr`)

Written by `scripts/translations.py`; don't edit it here. 0 of 2417 texts are reviewed. The rest are machine drafts that need a native speaker, and the report's and the dashboard's footers say so.

## How to review

1. Build a report and a dashboard and read them: `rapid-mmm report --lang fr` and `rapid-mmm dashboard --lang fr`.
2. Read the tables below. In a message, `{name}` is filled in; `{n, plural, one {…} other {…}}` and `{x, select, …}` choose words; `*word*` is emphasis. Keep the names in braces as they are.
3. Correct a text in `src/rapid_mmm/locales/fr.json`, then run `python scripts/translations.py stamp fr`.
4. Record what you reviewed: `python scripts/translations.py review fr --by <initials> --keys <start of key> …`.

## What to check

- [ ] Hedges are as strong as in the English: "likely", "unclear" and "not yet" must not become certain, and nothing says "proves" or "guarantees".
- [ ] The terms are the ones a marketing team uses, and each is used the same way throughout.
- [ ] Agreement (gender, number, case) is right for every channel name and count.
- [ ] Numbers, percentages, currency, dates and lists look native.
- [ ] Nothing is cut off or crowded on a slide.

## Choices to confirm

- [ ] Check this first. Out of home is "Affichage" (channel.out_of_home), which can also mean display ads, and business E shows it beside "Display". Suggested: "Affichage extérieur". It fits on every slide of business E's report. In the A7b table it prints at 12 px instead of 15, the size "Recherche payante" and "Vidéo en streaming" have there now.
- [ ] Channel names are written with a capital and without an article ("TV rapporte…", "Recherche payante : …"), so a sentence never has to agree with a name it can't know.
- [ ] Evidence grade: "niveau de preuve"; the four words are Solide, Probable, Incertain and Non fiable.
- [ ] Profit breakeven: "seuil de rentabilité". Revenue: "chiffre d'affaires", "CA" where space is tight.
- [ ] The next dollar: "1 $ de plus". Return per dollar: "pour 1 $".
- [ ] 90% range: "intervalle à 90 %". Go-dark test: "test d'arrêt". Flights: "vagues". Prior: "hypothèses de départ" on slides, "a priori" on the dashboard.
- [ ] Numbers use a comma, a narrow space between thousands, and k, M and Md; the currency follows the amount.
- [ ] A model's name after a noun doesn't agree: "sur ses propres courbes Bayésien hiérarchique" (scen.note_table). The regional pages say "sur les courbes de {model}", which works for every name.

## The report's main slides

| | Key | English | Français |
|---|---|---|---|
| draft | `rules.at_margin` | `` at a {margin} margin ``<br>follows the word profit or breakeven | `` avec une marge de {margin} `` |
| draft | `claim.clears_all` | `` {names} {strength, select, likely {{n, plural, one {probably clears} other {probably clear}}} other {{n, plural, one {clears} other {clear}}}} profit breakeven in {models, plural, =1 {the model} =2 {both models} other {all {models, spell} models}}{strength, select, ungraded { (not graded)} weak {, but {n, plural, one {is} other {are}} {graded}} other {}} ``<br>one or more channels return more than breakeven; probably only when strength is likely | `` {names} {strength, select, likely {{n, plural, one {dépasse} other {dépassent}} probablement} other {{n, plural, one {dépasse} other {dépassent}}}} le seuil de rentabilité dans {models, plural, =1 {le modèle} =2 {les deux modèles} other {les {models, spell} modèles}}{strength, select, ungraded { (sans niveau de preuve)} weak {, mais {n, plural, one {reste} other {restent}} {graded}} other {}} `` |
| draft | `claim.clears_every` | `` {names} {strength, select, likely {{n, plural, one {probably clears} other {probably clear}}} other {{n, plural, one {clears} other {clear}}}} profit breakeven in every model{strength, select, ungraded { (not graded)} weak {, but {n, plural, one {is} other {are}} {graded}} other {}} `` | `` {names} {strength, select, likely {{n, plural, one {dépasse} other {dépassent}} probablement} other {{n, plural, one {dépasse} other {dépassent}}}} le seuil de rentabilité dans tous les modèles{strength, select, ungraded { (sans niveau de preuve)} weak {, mais {n, plural, one {reste} other {restent}} {graded}} other {}} `` |
| draft | `claim.clears_every_region` | `` {names} {strength, select, likely {{n, plural, one {probably clears} other {probably clear}}} other {{n, plural, one {clears} other {clear}}}} profit breakeven in every region{strength, select, ungraded { (not graded)} weak {, but {n, plural, one {is} other {are}} {graded}} other {}} `` | `` {names} {strength, select, likely {{n, plural, one {dépasse} other {dépassent}} probablement} other {{n, plural, one {dépasse} other {dépassent}}}} le seuil de rentabilité dans toutes les régions{strength, select, ungraded { (sans niveau de preuve)} weak {, mais {n, plural, one {reste} other {restent}} {graded}} other {}} `` |
| draft | `claim.short_every` | `` {names} {strength, select, likely {{n, plural, one {probably falls short} other {probably fall short}}} other {{n, plural, one {falls short} other {fall short}}}} in every model{strength, select, ungraded { (not graded)} weak {, but {n, plural, one {is} other {are}} {graded}} other {}} `` | `` {names} {strength, select, likely {{n, plural, one {reste} other {restent}} probablement} other {{n, plural, one {reste} other {restent}}}} sous le seuil de rentabilité dans tous les modèles{strength, select, ungraded { (sans niveau de preuve)} weak {, mais {n, plural, one {est} other {sont}} {graded}} other {}} `` |
| draft | `claim.weak_too` | `` {names} {n, plural, one {does too but is} other {do too but are}} {graded} ``<br>the second clause after one of the claims above, for channels graded D | `` {names} {n, plural, one {aussi, mais reste} other {aussi, mais restent}} {graded} `` |
| draft | `reason.set_by_label` | `` What limits this grade ``<br>a colon and one sentence per reason follow | `` Ce qui limite ce niveau `` |
| draft | `reason.also_label` | `` Also holding it back ``<br>a colon and the secondary reasons follow | `` Autres freins `` |
| draft | `reason.identifiability` | `` This channel's spend didn't change enough on its own, or moved too closely with other channels, for the models to separate its effect. `` | `` Les dépenses de ce canal n'ont pas assez varié indépendamment, ou ont trop suivi celles d'autres canaux, pour que les modèles puissent isoler son effet. `` |
| draft | `reason.agreement` | `` The models disagree on how large its effect is. `` | `` Les modèles ne s'accordent pas sur l'ampleur de son effet. `` |
| draft | `reason.kb` | `` Known patterns for this kind of channel suggest part of its credit may belong to other media. `` | `` Ce que l'on sait de ce type de canal laisse penser qu'une partie de son effet pourrait revenir à d'autres médias. `` |
| draft | `reason.experiment` | `` What the tests show so far limits how far the models can be trusted here. `` | `` Ce que montrent les tests à ce jour limite la confiance à accorder aux modèles sur ce canal. `` |
| draft | `reason.convergence` | `` The model's estimate for this channel hasn't fully settled. `` | `` L'estimation du modèle pour ce canal n'est pas entièrement stabilisée. `` |
| draft | `reason.contradicted` | `` A validated test contradicts the model, so the test result takes precedence. `` | `` Un test validé contredit le modèle : c'est donc le résultat du test qui prime. `` |
| draft | `reason.blind_spot` | `` All the models rely on the same assumption here, so their agreement doesn't confirm the result. `` | `` Tous les modèles reposent ici sur la même hypothèse : leur accord ne confirme donc pas le résultat. `` |
| draft | `reason.no_test` | `` No test has confirmed it yet. `` | `` Aucun test ne l'a encore confirmé. `` |
| draft | `reason.same_engine` | `` Every model that passed its checks is the same kind of model, so there was nothing independent to compare it with. `` | `` Tous les modèles qui ont passé les contrôles de fiabilité sont du même type : il n'y avait donc aucun modèle indépendant auquel les comparer. `` |
| draft | `reason.one_model` | `` Only one model passed its health checks, so there was nothing to compare it with. `` | `` Un seul modèle a passé les contrôles de fiabilité : il n'y avait donc rien à quoi le comparer. `` |
| draft | `reason.failed_not_compared` | `` This model failed its health checks, so it wasn't compared with the others. `` | `` Ce modèle n'a pas passé les contrôles de fiabilité : il n'a donc pas été comparé aux autres. `` |
| draft | `reason.prediction_failed` | `` It didn't predict weeks the model hadn't seen well. `` | `` Il a mal prédit les semaines qu'il n'avait pas vues. `` |
| draft | `reason.no_holdout` | `` It hasn't been tested on weeks the model didn't see, because it was fitted on every available week. `` | `` Il n'a pas été testé sur des semaines qu'il n'avait pas vues, car il a été ajusté sur toutes les semaines disponibles. `` |
| draft | `reason.no_forecast` | `` It hasn't been tested on weeks the model didn't see, because its results don't include a forecast for those weeks. `` | `` Il n'a pas été testé sur des semaines qu'il n'avait pas vues, car ses résultats ne contiennent pas de prévision pour ces semaines. `` |
| draft | `reason.robyn` | `` Robyn reports a spread across candidate models rather than a probability range, so its figures stay directional. `` | `` Robyn indique un écart entre modèles candidats et non un intervalle de probabilité : ses chiffres restent donc indicatifs. `` |
| draft | `reason.failed` | `` The model failed its health checks. `` | `` Le modèle n'a pas passé ses contrôles de fiabilité. `` |
| draft | `reason.unknown` | `` This model's health checks couldn't be run, so its results are left out of this report's figures. `` | `` Les contrôles de fiabilité de ce modèle n'ont pas pu être effectués : ses résultats sont donc exclus des chiffres de ce rapport. `` |
| draft | `reason.unknown_not_compared` | `` This model's health checks couldn't be run, so it wasn't compared with the others. `` | `` Les contrôles de fiabilité de ce modèle n'ont pas pu être effectués : il n'a donc pas été comparé aux autres. `` |
| draft | `reason.nothing_assessed` | `` None of the evidence checks could be run for this channel. `` | `` Aucune des vérifications de preuve n'a pu être effectuée pour ce canal. `` |
| draft | `reason.prior_not_assessed` | `` We couldn't check how much of this estimate comes from the data rather than from the model's starting assumptions. `` | `` Nous n'avons pas pu vérifier quelle part de cette estimation vient des données plutôt que des hypothèses de départ du modèle. `` |
| draft | `reason.prior` | `` The data moved this estimate only a little from the model's starting assumptions. `` | `` Les données n'ont que peu éloigné cette estimation des hypothèses de départ du modèle. `` |
| draft | `reason.convergence_unknown` | `` The model's fitting checks weren't available, so we can't confirm its estimate settled. `` | `` Les contrôles d'ajustement du modèle n'étaient pas disponibles : nous ne pouvons donc pas confirmer que son estimation est stabilisée. `` |
| draft | `reason.other_data` | `` This model was fitted on a differently prepared version of the data, so it wasn't compared with the others. `` | `` Ce modèle a été ajusté sur une version des données préparée différemment : il n'a donc pas été comparé aux autres. `` |
| draft | `reason.calibration_no_channel` | `` This model was calibrated with a test result, but the version fitted without it doesn't include this channel, so we couldn't check whether the test changed the estimate. `` | `` Ce modèle a été calibré avec le résultat d'un test, mais la version ajustée sans ce test n'inclut pas ce canal : nous n'avons donc pas pu vérifier si le test a modifié l'estimation. `` |
| draft | `reason.calibration_unchecked` | `` This model was calibrated with a test result, but the version fitted without it wasn't available, so we couldn't check whether the test changed the estimate. `` | `` Ce modèle a été calibré avec le résultat d'un test, mais la version ajustée sans ce test n'était pas disponible : nous n'avons donc pas pu vérifier si le test a modifié l'estimation. `` |
| draft | `reason.data_blocked` | `` The data failed a basic check (such as repeated or missing weeks, or too short a history), so no result can be relied on until the data are fixed and the models refitted. `` | `` Les données n'ont pas passé un contrôle de base (semaines répétées ou manquantes, ou historique trop court) : aucun résultat n'est fiable tant que les données ne sont pas corrigées et les modèles réajustés. `` |
| draft | `note.robyn_range` | `` For Robyn, the range shows how much its candidate models differ, not statistical uncertainty. `` | `` Pour Robyn, l'intervalle montre l'écart entre ses modèles candidats, et non l'incertitude statistique. `` |
| draft | `note.forecast_weeks` | `` The forecast with no media kept {weeks, spell} unusual {weeks, plural, one {week} other {weeks}} that {models} left out{named, select, true { ({regions})} many { ({places} regions)} other {}}. Without {weeks, plural, one {it} other {them}}, the comparison could come out differently. ``<br>a forecast that uses no media is compared with models; some weeks were left out of the models' fits, not of the forecast's | `` La prévision sans médias a conservé {weeks, plural, one {une semaine inhabituelle} other {{weeks, spell} semaines inhabituelles}} que {models} {n, plural, one {a} other {ont}} {weeks, plural, one {exclue} other {exclues}}{named, select, true { ({regions})} many { ({places} régions)} other {}}. Sans {weeks, plural, one {cette semaine} other {ces semaines}}, la comparaison pourrait donner un autre résultat. `` |
| draft | `note.robyn_weeks` | `` Robyn kept {weeks, spell} unusual {weeks, plural, one {week} other {weeks}} that {models} left out{named, select, true { ({regions})} many { ({places} regions)} other {}}. If their results differ, {weeks, plural, one {that week} other {those weeks}} can be part of the reason. `` | `` Robyn a conservé {weeks, plural, one {une semaine inhabituelle} other {{weeks, spell} semaines inhabituelles}} que {models} {n, plural, one {a} other {ont}} {weeks, plural, one {exclue} other {exclues}}{named, select, true { ({regions})} many { ({places} régions)} other {}}. Si leurs résultats diffèrent, {weeks, plural, one {cette semaine peut} other {ces semaines peuvent}} l'expliquer en partie. `` |
| draft | `note.no_media` | `` {names} {n, plural, one {doesn't} other {don't}} predict the weeks left out of the fit better than a forecast with no media, so read {n, plural, one {its} other {their}} returns with caution. ``<br>names of models | `` {names} {n, plural, one {ne prédit} other {ne prédisent}} pas les semaines exclues de l'ajustement mieux qu'une prévision sans médias : lisez {n, plural, one {ses} other {leurs}} rendements avec prudence. `` |
| draft | `note.point_only` | `` {names} {n, plural, one {gives} other {give}} a single estimate, not a 90% range, so {n, plural, one {it} other {they}} can count against a conclusion but can't support one. ``<br>names of models | `` {names} {n, plural, one {donne} other {donnent}} une estimation unique, et non un intervalle à 90 % : {n, plural, one {elle} other {elles}} peut donc peser contre une conclusion, mais pas en appuyer une. `` |
| draft | `report.title` | `` {client} · Marketing mix results ``<br>the page's or the PDF's title | `` {client} · Résultats du marketing mix `` |
| draft | `report.phone` | `` Turn your phone sideways or pinch to zoom. The dashboard has a phone layout. ``<br>above the slides, on phones only | `` Tournez votre téléphone à l'horizontale ou pincez pour zoomer. Le tableau de bord est adapté au téléphone. `` |
| draft | `footer.line` | `` {client} · Marketing mix results · {period} `` | `` {client} · Résultats du marketing mix · {period} `` |
| draft | `cover.kicker` | `` COVER `` | `` COUVERTURE `` |
| draft | `cover.drives` | `` Media drives revenue. `` | `` Les médias génèrent des ventes. `` |
| draft | `cover.unsettled` | `` Media's return isn't settled yet. `` | `` Le rendement des médias n'est pas encore établi. `` |
| draft | `cover.find_out` | `` Now find out *which* media. ``<br>second line of the title; the word between asterisks is in the accent colour | `` Reste à savoir *quels canaux*. `` |
| draft | `cover.where` | `` Here is *where* to put it. ``<br>second line of the title, after Media drives revenue; it: the budget | `` Voici *où* investir. `` |
| draft | `cover.eyebrow` | `` MARKETING MIX RESULTS · {period} `` | `` RÉSULTATS DU MARKETING MIX · {period} `` |
| draft | `cover.subtitle` | `` {n, spell, cap} independent {n, plural, one {model} other {models}}, one evidence grade per channel, and the tests that turn unclear answers into decisions. `` | `` {n, spell, cap} {n, plural, one {modèle indépendant} other {modèles indépendants}}, un niveau de preuve par canal, et les tests qui transforment les réponses incertaines en décisions. `` |
| draft | `cover.subtitle_ungraded` | `` {n, spell, cap} independent {n, plural, one {model} other {models}} and the tests that turn unclear answers into decisions. The channels aren't graded yet. `` | `` {n, spell, cap} {n, plural, one {modèle indépendant} other {modèles indépendants}} et les tests qui transforment les réponses incertaines en décisions. Les canaux n'ont pas encore de niveau de preuve. `` |
| draft | `cover.subtitle_some` | `` {n, spell, cap} independent {n, plural, one {model} other {models}}, an evidence grade for {graded, spell} of {total, spell} channels, and the tests that turn unclear answers into decisions. ``<br>graded: the channels every model includes; total: every channel | `` {n, spell, cap} {n, plural, one {modèle indépendant} other {modèles indépendants}}, un niveau de preuve pour {graded, spell} {graded, plural, one {canal} other {canaux}} sur {total, spell}, et les tests qui transforment les réponses incertaines en décisions. `` |
| draft | `cover.period` | `` Period {period} `` | `` Période {period} `` |
| draft | `cover.weeks` | `` {n} weeks `` | `` {n} semaines `` |
| draft | `cover.regions` | `` {n} regions `` | `` {n} régions `` |
| draft | `cover.channels` | `` {n} channels `` | `` {n} canaux `` |
| draft | `agenda.kicker` | `` AGENDA `` | `` SOMMAIRE `` |
| draft | `agenda.headline` | `` What's inside `` | `` Au programme `` |
| draft | `agenda.answer` | `` The answer `` | `` La réponse `` |
| draft | `agenda.answer_sub` | `` What media returned, and how sure we are `` | `` Ce que les médias ont rapporté, et notre degré de certitude `` |
| draft | `agenda.questions` | `` Your questions `` | `` Vos questions `` |
| draft | `agenda.questions_sub` | `` What we can and can't answer yet `` | `` Ce à quoi nous pouvons répondre, ou pas encore `` |
| draft | `agenda.top10` | `` Top 10 findings `` | `` Les 10 constats clés `` |
| draft | `agenda.top10_sub` | `` The story in ten lines `` | `` L'essentiel en dix lignes `` |
| draft | `agenda.context` | `` Context `` | `` Contexte `` |
| draft | `agenda.context_sub` | `` Market, price, {measures, select, distribution {distribution} both {availability, distribution} other {availability}} and spend `` | `` Marché, prix, {measures, select, distribution {distribution} both {disponibilité, distribution} other {disponibilité}} et dépenses `` |
| draft | `agenda.channels` | `` Channels `` | `` Canaux `` |
| draft | `agenda.channels_sub` | `` Returns, investment map, model cross-check, saturation `` | `` Rendements, carte d'investissement, comparaison des modèles, saturation `` |
| draft | `agenda.experiments` | `` Experiments & roadmap `` | `` Tests et feuille de route `` |
| draft | `agenda.experiments_sub` | `` What we tested, what to test next `` | `` Ce que nous avons testé, ce qu'il faut tester ensuite `` |
| draft | `agenda.appendix` | `` Appendix `` | `` Annexe `` |
| draft | `agenda.appendix_sub_one` | `` Channel deep dives, effectiveness, data checks, model health, method ``<br>keys ending in _one, and ans.* and tool.* ending in _week or _time: the wording for data with one region or none, which names no region | `` Canaux, efficacité, contrôles, fiabilité des modèles, méthode `` |
| draft | `agenda.appendix_sub` | `` Regions, channel deep dives, effectiveness, data checks, model health, method `` | `` Régions, canaux, efficacité, contrôles, fiabilité des modèles, méthode `` |
| draft | `find.strongest` | `` {name} is the strongest signal: {range} per {one} in every model. `` | `` {name} donne le signal le plus fort : {range} pour {one} dans tous les modèles. `` |
| draft | `find.strongest_likely` | `` {name} is probably the strongest channel: {range} per {one} in every model. `` | `` {name} est probablement le canal le plus fort : {range} pour {one} dans tous les modèles. `` |
| draft | `find.strongest_weak` | `` {name} looks strongest: {range} per {one} in every model, but it is {graded}. `` | `` {name} semble le canal le plus fort : {range} pour {one} dans tous les modèles, mais reste {graded}. `` |
| draft | `find.strongest_most` | `` {name} is the strongest signal in {k} of {n} models: {range} per {one} across all {n, spell}. ``<br>k: the models that rank it first; always more than half, and never all | `` {name} donne le signal le plus fort dans {k} modèles sur {n} : {range} pour {one} sur l'ensemble des {n, spell}. `` |
| draft | `find.strongest_likely_most` | `` {name} is probably the strongest channel, first in {k} of {n} models: {range} per {one} across all {n, spell}. ``<br>k: the models that rank it first | `` {name} est probablement le canal le plus fort, en tête dans {k} modèles sur {n} : {range} pour {one} sur l'ensemble des {n, spell}. `` |
| draft | `find.strongest_weak_most` | `` {name} looks strongest in {k} of {n} models: {range} per {one} across all {n, spell}, but it is {graded}. ``<br>k: the models that rank it first | `` {name} semble le canal le plus fort dans {k} modèles sur {n} : {range} pour {one} sur l'ensemble des {n, spell}, mais reste {graded}. `` |
| draft | `find.strongest_none` | `` The models don't agree on the strongest channel: {counts}. ``<br>counts: TV comes first in 2, paid search in 1, and in 1 the top two are level | `` Les modèles ne s'accordent pas sur le canal le plus fort : {counts}. `` |
| draft | `find.first_in` | `` {name} comes first in {k} ``<br>k: a number of models; the first in the list after 'on the strongest channel:' | `` {name} arrive en tête dans {k} `` |
| draft | `find.also_first_in` | `` {name} in {k} ``<br>k: a number of models; the next in the same list | `` {name} dans {k} `` |
| draft | `find.level_in` | `` in {k} the top two are level ``<br>k: a number of models; the last in the same list | `` dans {k} les deux premiers sont à égalité `` |
| draft | `find.strongest_level` | `` No channel stands out as the strongest: in every model the top two are level. `` | `` Aucun canal ne se détache comme le plus fort : dans chaque modèle, les deux premiers sont à égalité. `` |
| draft | `find.strongest_none_sub` | `` Don't pick a channel to grow from this ranking alone. `` | `` Ne choisissez pas un canal à renforcer d'après ce seul classement. `` |
| draft | `find.tested_dark` | `` A test showed it drives sales ({lift} revenue when it went dark in {region}), but not yet how much. ``<br>went dark: the channel was switched off for the test | `` Un test a montré que ce canal génère des ventes ({lift} de chiffre d'affaires quand il a été coupé en région {region}), mais pas encore dans quelle mesure. `` |
| draft | `find.tested` | `` A test showed it drives sales, but not yet how much. `` | `` Un test a montré que ce canal génère des ventes, mais pas encore dans quelle mesure. `` |
| draft | `find.above` | `` {clause} ({range} per {one}). ``<br>one of the clears-breakeven claims, then the returns | `` {clause} ({range} pour {one}). `` |
| draft | `find.largest` | `` {name}, your biggest budget ({share}), {strength, select, likely {probably returns} other {returns}} {range} per {one}, {where, select, below {below profit breakeven in every model} above {above profit breakeven in every model} other {on both sides of profit breakeven, depending on the model}}{strength, select, weak {, but it is {graded}} ungraded { (not graded)} other {}}. `` | `` {name}, votre plus gros budget ({share}), {strength, select, likely {rapporte probablement} other {rapporte}} {range} pour {one}, {where, select, below {sous le seuil de rentabilité dans tous les modèles} above {au-dessus du seuil de rentabilité dans tous les modèles} other {de part et d'autre du seuil de rentabilité selon le modèle}}{strength, select, weak {, mais reste {graded}} ungraded { (sans niveau de preuve)} other {}}. `` |
| draft | `find.first_test_trim` | `` First in line for a test before it is trimmed. `` | `` À tester en priorité avant toute réduction. `` |
| draft | `find.first_test` | `` First in line for a test. `` | `` À tester en priorité. `` |
| draft | `find.no_design` | `` The test that matters most, but no design tried can read it yet. `` | `` Le test qui compte le plus, mais aucune des conceptions essayées ne permet encore de le lire. `` |
| draft | `find.unreadable` | `` {names, cap} can't be read yet. ``<br>the models can't separate these channels' effects yet | `` {names, cap} : effet encore impossible à lire. `` |
| draft | `find.unreadable_why` | `` Their budgets moved too little{years, plural, =0 {} other { over {years, spell} years}} to separate; planned variation fixes that. `` | `` Leurs budgets ont trop peu varié{years, plural, =0 {} =1 { en un an} other { en {years, spell} ans}} pour isoler leurs effets ; une variation planifiée y remédie. `` |
| draft | `missing.largest` | `` {name}, your biggest budget ({share}), isn't ranked or graded: {models} {m, plural, one {doesn't} other {don't}} include it. ``<br>models: the models without this channel; m: how many | `` {name}, votre plus gros budget ({share}) : ni rang ni niveau de preuve, car {models} ne l'{m, plural, one {inclut} other {incluent}} pas. `` |
| draft | `missing.finding` | `` {names, cap} ({share} of media spend) {n, plural, one {isn't} other {aren't}} ranked or graded: {models} {m, plural, one {doesn't} other {don't}} include {n, plural, one {it} other {them}}. ``<br>names: channels; n: how many; models: the models without them; m: how many (the same in every missing. text) | `` {names, cap} ({share} des dépenses média) : ni rang ni niveau de preuve, car {models} ne {n, plural, one {l'} other {les }}{m, plural, one {inclut} other {incluent}} pas. `` |
| draft | `missing.puts` | `` {model} puts it at {value} per {one} ``<br>it: a channel; the first model of a list, as in: Hierarchical Bayesian puts it at 2.64 per $1 and PyMC-Marketing at 2.68 | `` {model} l'estime à {value} pour {one} `` |
| draft | `missing.puts_too` | `` {model} at {value} ``<br>the next model in the same list | `` {model} à {value} `` |
| draft | `missing.not_shown` | `` {names, cap} {n, plural, one {isn't} other {aren't}} shown: {models} {m, plural, one {doesn't} other {don't}} include {n, plural, one {it} other {them}}. `` | `` {names, cap} {n, plural, one {n'apparaît} other {n'apparaissent}} pas ici : {models} ne {n, plural, one {l'} other {les }}{m, plural, one {inclut} other {incluent}} pas. `` |
| draft | `missing.not_graded` | `` {names, cap} {n, plural, one {isn't} other {aren't}} graded: {models} {m, plural, one {doesn't} other {don't}} include {n, plural, one {it} other {them}}. `` | `` {names, cap} : sans niveau de preuve, car {models} ne {n, plural, one {l'} other {les }}{m, plural, one {inclut} other {incluent}} pas. `` |
| draft | `missing.not_ranked` | `` {names, cap} {n, plural, one {isn't} other {aren't}} ranked or graded: {models} {m, plural, one {doesn't} other {don't}} include {n, plural, one {it} other {them}}. `` | `` {names, cap} : ni rang ni niveau de preuve, car {models} ne {n, plural, one {l'} other {les }}{m, plural, one {inclut} other {incluent}} pas. `` |
| draft | `missing.not_in_answer` | `` {names, cap} {n, plural, one {isn't} other {aren't}} in this answer: {models} {m, plural, one {doesn't} other {don't}} include {n, plural, one {it} other {them}}. `` | `` {names, cap} {n, plural, one {n'entre} other {n'entrent}} pas dans cette réponse : {models} ne {n, plural, one {l'} other {les }}{m, plural, one {inclut} other {incluent}} pas. `` |
| draft | `missing.returns` | `` {names, cap} ({share} of media spend) {n, plural, one {isn't} other {aren't}} ranked here: {models} {m, plural, one {doesn't} other {don't}} include {n, plural, one {it} other {them}}. Some of {n, plural, one {{names}'s} other {their}} effect may be in {m, plural, one {{models}'s} other {those models'}} other returns. `` | `` {names, cap} ({share} des dépenses média) {n, plural, one {n'entre} other {n'entrent}} pas dans ce classement : {models} ne {n, plural, one {l'} other {les }}{m, plural, one {inclut} other {incluent}} pas. Une partie de {n, plural, one {l'effet de {names}} other {leur effet}} peut se retrouver dans les autres rendements de {m, plural, one {{models}} other {ces modèles}}. `` |
| draft | `missing.map` | `` Your largest budget, {names}, isn't on this map: {models} {m, plural, one {doesn't} other {don't}} include it. `` | `` Votre plus gros budget, {names}, n'est pas sur cette carte : {models} ne l'{m, plural, one {inclut} other {incluent}} pas. `` |
| draft | `missing.scenarios` | `` These scenarios use {n, plural, =1 {the one model that includes} other {the {n, spell} models that include}} every channel. `` | `` Ces scénarios utilisent {n, plural, =1 {le seul modèle qui inclut} other {les {n, spell} modèles qui incluent}} tous les canaux. `` |
| draft | `missing.lacks` | `` {models} {m, plural, one {doesn't} other {don't}} include {names}. `` | `` {models} {m, plural, one {n'inclut} other {n'incluent}} pas {names}. `` |
| draft | `missing.breakdown` | `` {models} {m, plural, one {isn't} other {aren't}} shown: {m, plural, one {it doesn't} other {they don't}} include {names}, so {names}'s effect may be in {m, plural, one {its} other {their}} base sales. `` | `` {models} {m, plural, one {n'apparaît} other {n'apparaissent}} pas : {m, plural, one {il n'inclut} other {ils n'incluent}} pas {names}, dont l'effet peut donc se retrouver dans {m, plural, one {sa} other {leur}} base. `` |
| draft | `missing.no_regions` | `` No regional pages: no model with regions includes every channel. `` | `` Pas de pages régionales : aucun modèle par région n'inclut tous les canaux. `` |
| draft | `missing.funnel` | `` {names, cap} {n, plural, one {isn't} other {aren't}} in the returns here: {models} {m, plural, one {doesn't} other {don't}} include {n, plural, one {it} other {them}}. `` | `` {names, cap} {n, plural, one {n'entre} other {n'entrent}} pas dans les rendements présentés ici : {models} ne {n, plural, one {l'} other {les }}{m, plural, one {inclut} other {incluent}} pas. `` |
| draft | `missing.health` | `` Doesn't include {names} ``<br>under a model's return, which is left out | `` N'inclut pas {names} `` |
| draft | `exec.kicker` | `` EXECUTIVE SUMMARY `` | `` SYNTHÈSE `` |
| draft | `exec.earned` | `` Media earned {amount} for every {spent_in, select, none {unit} other {{one}}} spent. ``<br>amount: about $2.40 | `` Les médias ont rapporté {amount} pour {one}{spent_in, select, none {} other { dépensé}}. `` |
| draft | `exec.act` | `` {names, cap} {n, plural, one {is} other {are}} graded high enough to act on. `` | `` {names, cap} : niveau de preuve suffisant pour agir. `` |
| draft | `exec.ungraded` | `` The channels aren't graded yet, so don't move budget between them. `` | `` Les canaux n'ont pas encore de niveau de preuve : ne déplacez pas de budget entre eux. `` |
| draft | `exec.test_first` | `` Don't move budget between channels yet; test first. `` | `` Ne déplacez pas encore de budget entre les canaux : testez d'abord. `` |
| draft | `exec.evidence_first` | `` Don't move budget between channels yet; build the evidence first. ``<br>in place of 'test first' when no test can be recommended yet | `` Ne déplacez pas encore de budget entre les canaux : renforcez d'abord les preuves. `` |
| draft | `kpi.revenue` | `` Revenue driven by media `` | `` Chiffre d'affaires généré par les médias `` |
| draft | `kpi.of_revenue` | `` {share} of all revenue `` | `` {share} du chiffre d'affaires total `` |
| draft | `kpi.per_unit` | `` Revenue per {one}{spent_in, select, none {} other { of media}} `` | `` Chiffre d'affaires pour {one}{spent_in, select, none {} other { investi}} `` |
| draft | `kpi.across` | `` across {n, spell} {n, plural, one {model} other {models}} `` | `` sur {n, spell} {n, plural, one {modèle} other {modèles}} `` |
| draft | `kpi.across_whole` | `` {n, plural, =1 {in the one model} other {across the {n, spell} models}} with every channel `` | `` {n, plural, =1 {dans le seul modèle qui a} other {sur les {n, spell} modèles qui ont}} tous les canaux `` |
| draft | `kpi.spend` | `` Media spend `` | `` Dépenses média `` |
| draft | `kpi.channels` | `` {n} channels{years, plural, =0 {} other {, {years, spell} years}} `` | `` {n} canaux{years, plural, =0 {} =1 {, un an} other {, {years, spell} ans}} `` |
| draft | `kpi.at_margin` | `` At a {margin} margin `` | `` Avec une marge de {margin} `` |
| draft | `kpi.pays_back` | `` pays back ``<br>large, as a key figure: media pays back in profit | `` rentable `` |
| draft | `kpi.below` | `` below breakeven ``<br>large, as a key figure | `` sous le seuil `` |
| draft | `kpi.around` | `` ≈ breakeven ``<br>large, as a key figure | `` ≈ seuil `` |
| draft | `kpi.breakeven_is` | `` profit breakeven is {be} per {one} `` | `` {spent_in, select, none {le seuil est de} other {le seuil de rentabilité est de}} {be} pour {one} `` |
| draft | `step.test_design` | `` Test {name} in matched regions: {design}. ``<br>design: a 20-week pause | `` Tester {name} en régions appariées : {design}. `` |
| draft | `step.size_test` | `` Size {article} {name} test before funding it. ``<br>size: choose its regions and its length; article is English a or an | `` Dimensionner un test {name} avant de le financer. `` |
| draft | `step.no_test` | `` Don't fund {article} {name} test yet: no design tried can read it. ``<br>article is English a or an | `` Pas encore de test {name} : aucune conception essayée ne peut le lire. `` |
| draft | `exec.second_first` | `` Don't move budget between channels yet; fit a second kind of model first. `` | `` Ne déplacez pas encore de budget entre les canaux ; ajustez d'abord un deuxième type de modèle. `` |
| draft | `step.refit_missing` | `` Fit {models} again with {names} in {m, plural, one {it} other {them}}. ``<br>models: the models without these channels; m: how many models | `` Réajuster {models} en y incluant {names}. `` |
| draft | `step.second_model` | `` Fit a second kind of model on the same data{some, select, true { for {names}} other {}}. ``<br>names: only the channels one kind of model stands behind | `` Ajuster un deuxième type de modèle sur les mêmes données{some, select, true { ({names})} other {}}. `` |
| draft | `step.vary` | `` Vary {names} budgets in planned bursts. `` | `` Faire varier les budgets par vagues planifiées : {names}. `` |
| draft | `step.rerun_test` | `` Re-run the models once the test reads out. `` | `` Relancer les modèles une fois le test analysé. `` |
| draft | `step.rerun_bursts` | `` Re-run the models once the bursts have run. `` | `` Relancer les modèles une fois les vagues terminées. `` |
| draft | `step.rerun_quarter` | `` Re-run the models when the next quarter's data is in. `` | `` Relancer les modèles à l'arrivée des données du prochain trimestre. `` |
| draft | `move.add` | `` add to {names} ``<br>add budget to these channels; joined to the other moves with semicolons | `` augmenter {names} `` |
| draft | `move.cut` | `` cut {names} `` | `` réduire {names} `` |
| draft | `move.hold_margin` | `` hold {names} ({n, plural, one {it pays} other {they pay}} back on average, but {n, plural, one {its} other {their}} next {one_more} returns less than breakeven) `` | `` maintenir {names} ({n, plural, one {rentable} other {rentables}} en moyenne, mais {one_more} de plus rapporte moins que le seuil de rentabilité) `` |
| draft | `move.hold_unclear` | `` hold {names} ({n, plural, one {it pays} other {they pay}} back on average, but not every model shows {n, plural, one {its} other {their}} next {one_more} clearing breakeven) `` | `` maintenir {names} ({n, plural, one {rentable} other {rentables}} en moyenne, mais au moins un modèle ne montre pas que {one_more} de plus dépasse le seuil de rentabilité) `` |
| draft | `move.hold_mid` | `` hold {names} ({n, plural, one {its} other {their}} models put {n, plural, one {it} other {them}} on both sides of profit breakeven) `` | `` maintenir {names} (les modèles {n, plural, one {le} other {les}} placent de part et d'autre du seuil de rentabilité) `` |
| draft | `move.hold_rest` | `` hold {names} until the evidence is in `` | `` maintenir {names} en attendant les preuves `` |
| draft | `move.hold_missing` | `` hold {names} until every model includes {n, plural, one {it} other {them}} `` | `` maintenir {names} jusqu'à ce que tous les modèles {n, plural, one {l'incluent} other {les incluent}} `` |
| draft | `exec.decision_note` | `` Only channels graded A or B carry budget moves: add where every model's next {one_more} returns more than profit breakeven ({be} per {one}), cut where every model's average return is below it. `` | `` Seuls les canaux de niveau A ou B justifient un mouvement de budget : augmenter quand, dans tous les modèles, {one_more} de plus rapporte plus que le seuil de rentabilité ({be} pour {one}) ; réduire quand, dans tous les modèles, le rendement moyen est en dessous. `` |
| draft | `exec.hold_split` | `` Hold the channel split this quarter. `` | `` Conserver la répartition entre canaux ce trimestre. `` |
| draft | `exec.hold_note_ungraded` | `` The channels aren't graded yet, so no budget move has evidence behind it. `` | `` Les canaux n'ont pas encore de niveau de preuve : aucun mouvement de budget n'est étayé. `` |
| draft | `exec.hold_note` | `` Moving budget now would rest on numbers no model can yet stand behind. `` | `` Déplacer du budget maintenant reposerait sur des chiffres qu'aucun modèle ne peut encore étayer. `` |
| draft | `exec.footnote` | `` Return per {one} is revenue. Profit {margin} (a setting to confirm). ``<br>margin: at a 40% margin | `` Rendement pour {one} : en chiffre d'affaires. Profit {margin} (à confirmer). `` |
| draft | `exec.no_currency` | `` Amounts have no currency symbol because no model names its currency. `` | `` Les montants n'ont pas de symbole, car aucun modèle n'indique sa devise. `` |
| draft | `answers.standing` | `` A grade measures the evidence behind a number, not the chance that it's right. `` | `` Un niveau mesure la solidité des preuves derrière un chiffre, pas la probabilité qu'il soit juste. `` |
| draft | `answer.yes` | `` Yes `` | `` Oui `` |
| draft | `answer.partly` | `` Partly `` | `` En partie `` |
| draft | `answer.not_yet` | `` Not yet `` | `` Pas encore `` |
| draft | `q.kicker` | `` YOUR QUESTIONS `` | `` VOS QUESTIONS `` |
| draft | `q.drives` | `` Is media driving revenue? `` | `` Les médias génèrent-ils des ventes ? `` |
| draft | `q.drives_yes` | `` Every model puts it at {range} per {one}, and no model's 90% range reaches zero. `` | `` Tous les modèles l'estiment à {range} pour {one}, et aucun intervalle à 90 % n'atteint zéro. `` |
| draft | `q.drives_yes_whole` | `` {n, plural, =1 {The one model that includes every channel puts it at {range} per {one}, and its 90% range doesn't reach zero.} other {The {n, spell} models that include every channel put it at {range} per {one}, and no 90% range reaches zero.}} ``<br>used when some model lacks a channel (every key ending in _whole) | `` {n, plural, =1 {Le seul modèle qui inclut tous les canaux l'estime à {range} pour {one}, et son intervalle à 90 % n'atteint pas zéro.} other {Les {n, spell} modèles qui incluent tous les canaux l'estiment à {range} pour {one}, et aucun intervalle à 90 % n'atteint zéro.}} `` |
| draft | `q.drives_no_range` | `` No model gives a 90% range, so this can't be confirmed yet. `` | `` Aucun modèle ne donne d'intervalle à 90 % : ce point ne peut donc pas encore être confirmé. `` |
| draft | `q.drives_no_range_whole` | `` {n, plural, =1 {The one model that includes every channel doesn't give} =2 {Neither of the two models that include every channel gives} other {None of the {n, spell} models that include every channel gives}} a 90% range, so this can't be confirmed yet. `` | `` {n, plural, =1 {Le seul modèle qui inclut tous les canaux ne donne pas} other {Aucun des {n, spell} modèles qui incluent tous les canaux ne donne}} d'intervalle à 90 % : ce point ne peut donc pas encore être confirmé. `` |
| draft | `q.drives_zero_range` | `` At least one model's 90% range reaches zero. `` | `` L'intervalle à 90 % d'au moins un modèle atteint zéro. `` |
| draft | `q.drives_zero` | `` At least one model puts media's effect at zero or below. `` | `` Au moins un modèle estime l'effet des médias nul ou négatif. `` |
| draft | `q.drives_path` | `` A test on the largest channel shows whether media moves sales. `` | `` Un test sur le plus gros canal montre si les médias font bouger les ventes. `` |
| draft | `q.profit` | `` Does media pay back in profit {margin}? ``<br>margin: at a 40% margin | `` Les médias sont-ils rentables {margin} ? `` |
| draft | `q.profit_yes` | `` Breakeven is {be}. Every model's 90% range is above it. `` | `` Le seuil de rentabilité est de {be}. L'intervalle à 90 % de chaque modèle est au-dessus. `` |
| draft | `q.profit_no` | `` Breakeven is {be}. Every model's 90% range is below it. `` | `` Le seuil de rentabilité est de {be}. L'intervalle à 90 % de chaque modèle est en dessous. `` |
| draft | `q.profit_no_path` | `` Shift budget toward channels above breakeven once they are graded B or better. `` | `` Déplacer le budget vers les canaux au-dessus du seuil dès qu'ils atteignent le niveau B ou mieux. `` |
| draft | `q.profit_partly` | `` Breakeven is {be}. {above, plural, =0 {No models sit} =1 {One model sits} other {{above, spell, cap} models sit}} above it, {below, spell} below. `` | `` Le seuil de rentabilité est de {be}. Modèles au-dessus : {above, spell} ; en dessous : {below, spell}. `` |
| draft | `q.profit_yes_whole` | `` Breakeven is {be}. {n, plural, =1 {The 90% range of the one model that includes every channel is} other {The 90% ranges of the {n, spell} models that include every channel are}} above it. `` | `` Le seuil de rentabilité est de {be}. {n, plural, =1 {L'intervalle à 90 % du seul modèle qui inclut tous les canaux est} other {Les intervalles à 90 % des {n, spell} modèles qui incluent tous les canaux sont}} au-dessus. `` |
| draft | `q.profit_no_whole` | `` Breakeven is {be}. {n, plural, =1 {The 90% range of the one model that includes every channel is} other {The 90% ranges of the {n, spell} models that include every channel are}} below it. `` | `` Le seuil de rentabilité est de {be}. {n, plural, =1 {L'intervalle à 90 % du seul modèle qui inclut tous les canaux est} other {Les intervalles à 90 % des {n, spell} modèles qui incluent tous les canaux sont}} en dessous. `` |
| draft | `q.profit_partly_whole` | `` Breakeven is {be}. {n, plural, =1 {The one model that includes every channel sits {above, plural, =0 {below} other {above}} it.} other {Of the {n, spell} models that include every channel, {above, plural, =0 {{n, plural, =2 {neither sits above it.} other {none sits above it, {below, spell} below.}}} =1 {one sits above it, {below, spell} below.} other {{above, spell} sit above it, {below, spell} below.}}}} `` | `` Le seuil de rentabilité est de {be}. {n, plural, =1 {Le seul modèle qui inclut tous les canaux se situe {above, plural, =0 {en dessous} other {au-dessus}}.} other {Parmi les {n, spell} modèles qui incluent tous les canaux, au-dessus : {above, spell} ; en dessous : {below, spell}.}} `` |
| draft | `q.profit_partly_path` | `` Confirm the margin, then one channel test narrows the range. `` | `` Confirmer la marge, puis un test sur un canal resserre l'intervalle. `` |
| draft | `q.profit_partly_path_no_test` | `` Confirm the margin, then re-run the models on new data, which can narrow the range. ``<br>when no test can be recommended yet | `` Confirmer la marge, puis relancer les modèles sur de nouvelles données, ce qui peut resserrer l'intervalle. `` |
| draft | `q.more` | `` Which channels deserve more budget? `` | `` Quels canaux méritent plus de budget ? `` |
| draft | `q.more_yes` | `` {names, cap}: the next {one_more} returns more than profit breakeven in every model, graded {grades}. ``<br>grades: letters, such as A and B | `` {names, cap} : {one_more} de plus rapporte plus que le seuil de rentabilité dans tous les modèles, niveau {grades}. `` |
| draft | `q.held_margin` | `` {names, cap} {n, plural, one {pays} other {pay}} back on average, but {n, plural, one {its} other {their}} next {one_more} returns less than breakeven. `` | `` {names, cap} : {n, plural, one {rentable} other {rentables}} en moyenne, mais {one_more} de plus rapporte moins que le seuil de rentabilité. `` |
| draft | `q.held_unclear` | `` {names, cap} {n, plural, one {pays} other {pay}} back on average, but not every model shows {n, plural, one {its} other {their}} next {one_more} clearing breakeven. `` | `` {names, cap} : {n, plural, one {rentable} other {rentables}} en moyenne, mais au moins un modèle ne montre pas que {one_more} de plus dépasse le seuil de rentabilité. `` |
| draft | `q.held_path` | `` Hold their spend; the budget scenarios show where {spent_in, select, dollars {a dollar} none {a unit} other {{one}}} moved earns more. `` | `` Maintenir ces dépenses ; les scénarios de budget montrent où {spent_in, select, none {1 unité déplacée} other {{one} déplacé}} rapporte davantage. `` |
| draft | `q.more_clear` | `` {names, cap} {n, plural, one {clears} other {clear}} profit breakeven in every model, {grades, select, none {but the channels aren't graded yet} low {but no channel is graded A or B} other {but no channel graded A or B does}}. `` | `` {names, cap} {n, plural, one {dépasse} other {dépassent}} le seuil de rentabilité dans tous les modèles, {grades, select, none {mais les canaux n'ont pas encore de niveau de preuve} low {mais aucun canal n'est de niveau A ou B} other {mais aucun canal de niveau A ou B n'y parvient}}. `` |
| draft | `q.more_first` | `` {name, cap} looks strongest, {grades, select, none {but the channels aren't graded yet} low {but no channel is graded A or B} other {but no channel graded A or B clears profit breakeven in every model}}. `` | `` {name, cap} semble le canal le plus fort, {grades, select, none {mais les canaux n'ont pas encore de niveau de preuve} low {mais aucun canal n'est de niveau A ou B} other {mais aucun canal de niveau A ou B ne dépasse le seuil de rentabilité dans tous les modèles}}. `` |
| draft | `q.more_most` | `` {name, cap} looks strongest in {k} of {n} models, {grades, select, none {but the channels aren't graded yet} low {but no channel is graded A or B} other {but no channel graded A or B clears profit breakeven in every model}}. `` | `` {name, cap} semble le canal le plus fort dans {k} modèles sur {n}, {grades, select, none {mais les canaux n'ont pas encore de niveau de preuve} low {mais aucun canal n'est de niveau A ou B} other {mais aucun canal de niveau A ou B ne dépasse le seuil de rentabilité dans tous les modèles}}. `` |
| draft | `q.more_split` | `` The models don't agree on the strongest channel, {grades, select, none {and the channels aren't graded yet} low {and no channel is graded A or B} other {and no channel graded A or B clears profit breakeven in every model}}. `` | `` Les modèles ne s'accordent pas sur le canal le plus fort, {grades, select, none {et les canaux n'ont pas encore de niveau de preuve} low {et aucun canal n'est de niveau A ou B} other {et aucun canal de niveau A ou B ne dépasse le seuil de rentabilité dans tous les modèles}}. `` |
| draft | `q.more_level` | `` No channel stands out as the strongest, {grades, select, none {and the channels aren't graded yet} low {and no channel is graded A or B} other {and no channel graded A or B clears profit breakeven in every model}}. ``<br>in every model the top two channels print the same return | `` Aucun canal ne se détache comme le plus fort, {grades, select, none {et les canaux n'ont pas encore de niveau de preuve} low {et aucun canal n'est de niveau A ou B} other {et aucun canal de niveau A ou B ne dépasse le seuil de rentabilité dans tous les modèles}}. `` |
| draft | `q.more_ungraded_path` | `` Grading the models shows which channels can carry a budget move. `` | `` Évaluer les modèles montre quels canaux peuvent justifier un mouvement de budget. `` |
| draft | `q.route_test` | `` {article} {name} test ``<br>one of the next steps listed below; article is English a or an | `` un test {name} `` |
| draft | `q.route_second` | `` a second kind of model on the same data{some, select, true { for {names}} other {}} ``<br>one of the next steps listed below | `` un deuxième type de modèle sur les mêmes données{some, select, true { ({names})} other {}} `` |
| draft | `q.route_vary` | `` planned spend variation on {names} `` | `` une variation planifiée des dépenses ({names}) `` |
| draft | `q.route` | `` Next steps to a B: {steps}. ``<br>B: the grade | `` Pour atteindre le niveau B : {steps}. `` |
| draft | `q.less` | `` Which channels should get less? `` | `` Quels canaux devraient recevoir moins ? `` |
| draft | `q.less_yes` | `` {names, cap}: below profit breakeven in every model and graded A or B. `` | `` {names, cap} : sous le seuil de rentabilité dans tous les modèles et de niveau A ou B. `` |
| draft | `q.less_no` | `` {names, cap} {n, plural, one {sits} other {sit}} below profit breakeven in every model, {grades, select, none {not graded} other {graded {letters}{some_ungraded, select, true { or not graded} other {}}}}. ``<br>letters: C or D | `` {names, cap} : sous le seuil de rentabilité dans tous les modèles, {grades, select, none {sans niveau de preuve} other {de niveau {letters}{some_ungraded, select, true { ou sans niveau} other {}}}}. `` |
| draft | `q.less_path` | `` Test before trimming: a low C can still turn out to be wrong. ``<br>C: the grade | `` Tester avant de réduire : un canal bas de niveau C peut encore se révéler mal estimé. `` |
| draft | `q.less_path_no_test` | `` Wait for stronger evidence before trimming: a low C can still turn out to be wrong. ``<br>C: the grade; when no test can be recommended yet | `` Attendre des preuves plus solides avant de réduire : un canal bas de niveau C peut encore se révéler mal estimé. `` |
| draft | `q.less_path_ungraded` | `` Test before cutting a channel: without a grade, its estimated return could be off in either direction. `` | `` Tester avant de réduire un canal : sans niveau de preuve, son rendement estimé peut être faux dans un sens comme dans l'autre. `` |
| draft | `q.less_none` | `` No channel is below profit breakeven in every model. `` | `` Aucun canal n'est sous le seuil de rentabilité dans tous les modèles. `` |
| draft | `q.less_none_path` | `` Channel tests narrow the ranges enough to tell. `` | `` Des tests par canal resserrent assez les intervalles pour trancher. `` |
| draft | `q.less_none_path_no_test` | `` Re-run the models on new data, which can narrow the ranges. ``<br>when no test can be recommended yet | `` Relancer les modèles sur de nouvelles données, ce qui peut resserrer les intervalles. `` |
| draft | `q.next` | `` What should we test next? `` | `` Que faut-il tester ensuite ? `` |
| draft | `q.next_design` | `` {name}: {design} in {treated} of {regions} regions has {article} {chance} chance of a clear answer. It is graded {grade}, and {raises}. ``<br>design: a 20-week pause; raises: a test is the only way to raise its grade; article is English a or an | `` {name} : {design} dans {treated} des {regions} régions a {chance} de chances de donner une réponse claire. Son niveau est {grade}, et {raises}. `` |
| draft | `q.next_confirms` | `` The test would confirm its return, not change the plan to hold it. `` | `` Le test confirmerait son rendement, sans changer la décision de maintenir son budget. `` |
| draft | `q.next_matters` | `` {name} matters more, but {no_design}. ``<br>no_design: no design tried reaches the 80% target: the closest, a 20-week pause, has 40% | `` {name} compte davantage, mais {no_design}. `` |
| draft | `q.next_none` | `` {name} matters most, but {no_design}. {others, select, true {No other channel's test gets there either, so there is} other {So there is}} no test we can recommend yet. `` | `` {name} compte le plus, mais {no_design}. {others, select, true {Les tests des autres canaux n'y parviennent pas non plus : nous} other {Nous}} ne pouvons donc pas encore recommander de test. `` |
| draft | `q.next_missing` | `` {name} takes {share} of media spend and {models} {m, plural, one {doesn't} other {don't}} include it, so the models can't say yet which channel matters most to test. `` | `` {name} représente {share} des dépenses média et {models} ne l'{m, plural, one {inclut} other {incluent}} pas : les modèles ne peuvent donc pas encore dire quel canal tester en priorité. `` |
| draft | `q.next_unchecked` | `` {name}: {share} of spend, graded {grade}, and {raises}. Whether a test can read it hasn't been checked: {why}. ``<br>why: the run has no weekly data by region | `` {name} : {share} des dépenses, niveau {grade}, et {raises}. Nul n'a encore vérifié si un test peut le mesurer : {why}. `` |
| draft | `q.next_unchecked_path` | `` Size the test on weekly data, by enough regions, before funding it. `` | `` Dimensionner le test sur des données hebdomadaires, avec assez de régions, avant de le financer. `` |
| draft | `q.next_help` | `` WHAT WOULD HELP {name} ``<br>heading: what would make the channel's test readable | `` CE QUI AIDERAIT · {name} `` |
| draft | `test.design` | `` {article} {weeks}-week {kind, select, pause {pause} other {test at double the spend}} ``<br>a test design, inside a sentence: a 20-week pause of the channel's spend | `` {kind, select, pause {une pause} other {un test à dépenses doublées}} de {weeks} semaines `` |
| draft | `test.raises.only` | `` a test is the only way to raise its grade ``<br>these five follow: It is graded C, and | `` seul un test peut relever ce niveau `` |
| draft | `test.raises.step` | `` a test is one of the steps that raise its grade `` | `` un test est l'une des étapes qui relèvent ce niveau `` |
| draft | `test.raises.first` | `` a test is the first step to raise its grade `` | `` un test est la première étape pour relever ce niveau `` |
| draft | `test.raises.or` | `` its first step is to {action} ``<br>action: vary its spend more, by region or over time, or run a test | `` voici la première étape : {action} `` |
| draft | `test.raises.then` | `` its first step is to {action}; the test comes after ``<br>action: refit the model and let it settle for longer | `` voici la première étape : {action} ; le test vient ensuite `` |
| draft | `test.short.target` | `` no design tried{whole, select, all { on all {regions, spell} regions} kept { on the {regions, spell} regions kept} other {}} reaches the {target} target{alarmed, select, true { within the {limit} false-alarm limit} other {}}{unmatched, select, true { with well-matched regions} other {}}: the closest, {design}, has {chance} ``<br>the target is an 80% chance of a clear answer; unmatched: the test and control regions differ too much before the test | `` aucune conception essayée{whole, select, all { sur l'ensemble des {regions, spell} régions} kept { sur les {regions, spell} régions gardées} other {}} n'atteint l'objectif de {target}{alarmed, select, true { dans la limite de {limit} de fausses alertes} other {}}{unmatched, select, true { avec des régions bien appariées} other {}} : la plus proche, {design}, atteint {chance} `` |
| draft | `test.short.alarms` | `` no design tried{whole, select, all { on all {regions, spell} regions} kept { on the {regions, spell} regions kept} other {}} stays within the {limit} false-alarm limit{unmatched, select, true { with well-matched regions} other {}}: the closest, {design}, has {alarms} `` | `` aucune des conceptions essayées{whole, select, all { sur l'ensemble des {regions, spell} régions} kept { sur les {regions, spell} régions gardées} other {}} ne respecte la limite de {limit} de fausses alertes{unmatched, select, true { avec des régions bien appariées} other {}} : la plus proche, {design}, en a {alarms} `` |
| draft | `test.short.unchecked` | `` no design tried can be checked against this history `` | `` aucune des conceptions essayées ne peut être vérifiée sur cet historique `` |
| draft | `test.windows` | `` {n, spell} separate past {n, plural, one {window} other {windows}} ``<br>stretches of past weeks as long as the test, used to simulate it | `` {n, plural, one {une période passée distincte} other {{n, spell} périodes passées distinctes}} `` |
| draft | `test.few` | `` That is few, so size it again before funding it. `` | `` C'est peu : à redimensionner avant de financer. `` |
| draft | `test.note` | `` The test's chance of a clear answer is simulated on {windows}. `` | `` Chances de réponse claire simulées sur {windows}. `` |
| draft | `test.on_air` | `` Timed to its flights, {on} of the {weeks} weeks are on air. `` | `` Calé sur ses vagues, le test compte {on} semaines à l'antenne sur {weeks}. `` |
| draft | `test.never_off` | `` {name} was never off, so what a pause costs is read from the models' curves. `` | `` {name} n'a jamais été coupé : le coût d'une pause est lu sur les courbes des modèles. `` |
| draft | `test.past_test` | `` A past test ran in the weeks that match the regions: wait until it is behind them, or leave its regions out. `` | `` Un test passé a eu lieu pendant les semaines qui servent à apparier les régions : attendre qu'elles soient dépassées, ou exclure ses régions. `` |
| draft | `test.no_range` | `` The chance figures here can't be trusted: no model gives a range for the effect, so each estimate counts as certain and the chance leaves out how far off it could be. ``<br>chance: of a clear answer from the test | `` Les chances indiquées ici ne sont pas fiables : aucun modèle ne donne d'intervalle pour l'effet ; chaque estimation compte donc comme certaine, et les chances ne tiennent pas compte de l'erreur possible. `` |
| draft | `test.no_revenue.recent` | `` {names} {n, plural, one {is} other {are}} left out of the test: with no revenue in the last {weeks} weeks, there is nothing to match {n, plural, one {it} other {them}} on. ``<br>names: regions | `` {n, plural, one {Région laissée} other {Régions laissées}} hors du test : {names}. Sans chiffre d'affaires sur les {weeks} dernières semaines, rien ne permet de {n, plural, one {l'apparier} other {les apparier}}. `` |
| draft | `test.no_revenue.earlier` | `` {names} ({share} of revenue in the last {weeks} weeks) {n, plural, one {is} other {are}} left out of the test: {n, plural, one {it has} other {they have}} no revenue in some of the past weeks that check the test. ``<br>names: regions, for example one that opened recently | `` {n, plural, one {Région laissée} other {Régions laissées}} hors du test : {names} ({share} du chiffre d'affaires des {weeks} dernières semaines). Aucun chiffre d'affaires pendant une partie des semaines passées qui servent à vérifier le test. `` |
| draft | `test.match.gap` | `` Before the test, the test and control regions are {level} standard deviations apart in level and {trend} in trend, against a limit of {limit}. ``<br>level and trend: of the regions' weekly sales | `` Avant le test, les régions testées et témoins diffèrent de {level} écart-type en niveau et de {trend} en tendance, pour une limite de {limit}. `` |
| draft | `test.match.split` | `` Another even split{longer, select, true {, matched on {weeks} weeks of history,} other {}} brings them within it: {names} against the others{dropped, select, true {, leaving out {left}} other {}}. Size the test on that split. ``<br>within it: the limit in the sentence before; names, left: regions | `` Une autre répartition égale{longer, select, true {, appariée sur {weeks} semaines d'historique,} other {}} respecte cette limite : {names} face aux autres{dropped, select, true {, sans {left}} other {}}. Dimensionner le test sur cette répartition. `` |
| draft | `test.match.leave` | `` Leaving out {names} brings the others within it. ``<br>within it: the limit in the sentence before; names: one or two regions | `` Sans {names}, les autres régions respectent cette limite. `` |
| draft | `test.without.chance` | `` On the other {n, spell} regions, {design} has {article} {chance} chance of a clear answer and {alarms} false alarms, from {windows}{short, select, no {} target {: still short of the {target} target} alarms {: over the {limit} false-alarm limit} other {, but they still don't match well enough}}. ``<br>design: a 20-week pause; windows: six separate past windows; article is English a or an | `` Sur les {n, spell} autres régions, {design} a {chance} de chances de donner une réponse claire et {alarms} de fausses alertes, d'après {windows}{short, select, no {} target { : c'est encore sous l'objectif de {target}} alarms { : c'est au-dessus de la limite de {limit} de fausses alertes} other {, mais elles ne sont toujours pas assez bien appariées}}. `` |
| draft | `test.without.unchecked` | `` No design on the other {n, spell} regions can be checked against this history. `` | `` Aucune conception sur les {n, spell} autres régions ne peut être vérifiée sur cet historique. `` |
| draft | `test.without.unsized` | `` Its chance of a clear answer isn't known until then. ``<br>until the test is sized, in the sentence before | `` D'ici là, ses chances de donner une réponse claire ne sont pas connues. `` |
| draft | `test.without.cover` | `` {meets, select, true {That design reaches the target, but it isn't recommended here: it} other {The test}} wouldn't cover {names}, which {n, plural, one {brings} other {bring}} in {share} of revenue. ``<br>names: the regions left out of the test | `` {meets, select, true {Cette conception atteint l'objectif, mais elle n'est pas recommandée ici : elle} other {Le test}} ne couvrirait pas {names}, soit {share} du chiffre d'affaires. `` |
| draft | `test.match.longer` | `` Matching them on {weeks} weeks of history instead of {now} brings them within it: size the test that way. ``<br>within it: the limit in the sentence before | `` Les apparier sur {weeks} semaines d'historique au lieu de {now} respecte cette limite : dimensionner le test ainsi. `` |
| draft | `test.match.few` | `` the number of regions is the limit: no even split of these {n, spell} matches well enough, even on {weeks} weeks of history{dropped, select, true { or with any one of them left out} other {}}. ``<br>starts in lower case after a label; capitalised as a sentence | `` le nombre de régions est la limite : aucune répartition égale de ces {n, spell} régions ne les apparie assez bien, même sur {weeks} semaines d'historique{dropped, select, true { ou sans l'une d'elles} other {}}. `` |
| draft | `test.match.smaller` | `` split the data into smaller regions, such as cities or provinces, which gives more ways to match them. ``<br>starts in lower case after a label; capitalised as a sentence | `` découper les données en régions plus petites, par exemple des villes ou des provinces, ce qui offre plus de façons de les apparier. `` |
| draft | `test.match.none` | `` No split of these regions we tried{longer, select, true {, or longer history to match them on,} other {}} brings them within it. ``<br>within it: the limit in the sentence before | `` Aucune des répartitions de ces régions essayées{longer, select, true {, même avec un historique d'appariement plus long,} other {}} ne respecte cette limite. `` |
| draft | `test.help.regions` | `` Twice as many regions would bring {design} to about {chance}{met, select, true {} other {, still short}}{unmatched, select, true {, if they matched well} other {}}. `` | `` Avec deux fois plus de régions, {design} atteindrait environ {chance}{met, select, true {} other {, ce qui reste insuffisant}}{unmatched, select, true {, à condition de bien les apparier} other {}}. `` |
| draft | `test.help.longer` | `` {design, cap} gets {chance}, but with {alarms} false alarms against a limit of {limit}. `` | `` {design, cap} atteint {chance}, mais avec {alarms} de fausses alertes pour une limite de {limit}. `` |
| draft | `test.help.double` | `` Doubling the spend instead of pausing it gets at most {chance}{over, select, true {, with {alarms} false alarms against a limit of {limit}} other {}}. `` | `` Doubler les dépenses, sans pause, donne au plus {chance}{over, select, true {, avec {alarms} de fausses alertes pour une limite de {limit}} other {}}. `` |
| draft | `test.help.none` | `` No longer test, doubled spend or larger set of regions tried gets there either. `` | `` Aucun test plus long, à dépenses doublées ou sur plus de régions parmi ceux essayés n'y parvient non plus. `` |
| draft | `test.why.no_weekly` | `` the run has no weekly data by region `` | `` l'analyse n'a pas de données hebdomadaires par région `` |
| draft | `test.why.no_spend` | `` the weekly data doesn't hold every channel's spend `` | `` les données hebdomadaires ne contiennent pas les dépenses de tous les canaux `` |
| draft | `test.why.unreadable` | `` the weekly data can't be read by region `` | `` les données hebdomadaires ne peuvent pas être lues par région `` |
| draft | `test.why.few_regions` | `` a test needs at least {n, spell} regions `` | `` un test demande au moins {n, spell} régions `` |
| draft | `q.next_ungraded` | `` The channels aren't graded yet, so no test is ranked. `` | `` Les canaux n'ont pas encore de niveau de preuve : aucun test n'est donc classé. `` |
| draft | `q.next_ungraded_path` | `` Grading the models ranks the tests. `` | `` Évaluer les modèles permet de classer les tests. `` |
| draft | `q.next_no` | `` No channel's grade is held down by something a test can fix. `` | `` Aucun canal n'est freiné par un point qu'un test peut régler. `` |
| draft | `q.next_second` | `` No test can raise a grade until a second kind of model is fitted. `` | `` Aucun test ne peut améliorer un niveau de preuve tant qu'un deuxième type de modèle n'est pas ajusté. `` |
| draft | `q.next_second_path` | `` Fit a second kind of model on the same data first, so the two can be compared. `` | `` Ajuster d'abord un deuxième type de modèle sur les mêmes données, pour pouvoir comparer les deux. `` |
| draft | `q.next_no_path` | `` Each channel's own next step comes first. `` | `` La prochaine étape propre à chaque canal passe en premier. `` |
| draft | `q.next_no_step` | `` No step raises these grades yet. Each channel's deep dive says why. `` | `` Aucune étape n'améliore encore ces niveaux de preuve. L'analyse de chaque canal explique pourquoi. `` |
| draft | `q.all_answered` | `` All {n, spell} questions are answered now. `` | `` Les {n, spell} questions ont toutes une réponse. `` |
| draft | `q.count` | `` {yes, spell, cap} of {n, spell} questions {yes, plural, =1 {is} other {are}} answered now. `` | `` Questions déjà résolues : {yes, plural, =0 {aucune} one {une} other {{yes, spell}}} sur {n, spell}. `` |
| draft | `q.rules` | `` Yes / Partly / Not yet follow fixed rules on the models' 90% ranges and the channel grades. `` | `` Oui / En partie / Pas encore suivent des règles fixes sur les intervalles à 90 % des modèles et le niveau de preuve des canaux. `` |
| draft | `q.rules_ungraded` | `` Yes / Partly / Not yet follow fixed rules on the models' 90% ranges. This report has no channel grades yet. `` | `` Oui / En partie / Pas encore suivent des règles fixes sur les intervalles à 90 % des modèles. Ce rapport n'a pas encore de niveau de preuve par canal. `` |
| draft | `top.kicker` | `` TOP 10 FINDINGS `` | `` LES 10 CONSTATS CLÉS `` |
| draft | `top.drove` | `` Media drove {share} of revenue, {range} per {one} across {n, spell} {n, plural, one {model} other {models}}. `` | `` Les médias ont généré {share} du chiffre d'affaires, soit {range} pour {one}, sur {n, spell} {n, plural, one {modèle} other {modèles}}. `` |
| draft | `top.drove_whole` | `` Media drove {share} of revenue, {range} per {one} {n, plural, =1 {in the one model} other {across the {n, spell} models}} with every channel. `` | `` Les médias ont généré {share} du chiffre d'affaires, soit {range} pour {one}, {n, plural, =1 {dans le seul modèle qui a} other {sur les {n, spell} modèles qui ont}} tous les canaux. `` |
| draft | `top.drove_sub` | `` {verdict, select, above {Above} below {Below} other {Around}} profit breakeven {margin}. ``<br>margin: at a 40% margin | `` {verdict, select, above {Au-dessus du} below {Sous le} other {Autour du}} seuil de rentabilité {margin}. `` |
| draft | `top.next_less` | `` The next {one_more} returns {range}{spent_in, select, dollars { per {one}} other {}}, less than it costs. `` | `` {one_more} de plus rapporte {range}, soit moins {spent_in, select, none {qu'elle} other {qu'il}} ne coûte. `` |
| draft | `top.next` | `` The next {one_more} returns {range}{spent_in, select, dollars { per {one}} other {}}. `` | `` {one_more} de plus rapporte {range}. `` |
| draft | `top.weak` | `` {names, cap} {n, plural, one {returns} other {return}} under {one_back} per {one} in most models. `` | `` {names, cap} {n, plural, one {rapporte} other {rapportent}} moins de {one_back} pour {one} dans la plupart des modèles. `` |
| draft | `top.weak_sub` | `` Candidates to trim, after a test. `` | `` À réduire éventuellement, après un test. `` |
| draft | `top.weak_sub_no_test` | `` Candidates to trim, once the evidence is stronger. ``<br>when no test can be recommended yet | `` À réduire éventuellement, une fois les preuves plus solides. `` |
| draft | `top.spread` | `` {name} ranges from {lo} to {hi} per {one} depending on the model. `` | `` {name} varie de {lo} à {hi} pour {one} selon le modèle. `` |
| draft | `top.spread_sub` | `` Don't act on any single number for it. `` | `` Ne vous fiez à aucun de ces chiffres pris isolément. `` |
| draft | `top.regions_differ` | `` Media's share of revenue is highest in {high} ({high_share}) and lowest in {low} ({low_share}). `` | `` La part des médias dans le chiffre d'affaires est la plus forte en région {high} ({high_share}) et la plus faible en région {low} ({low_share}). `` |
| draft | `top.regions_differ_sub` | `` Regional splits are worth testing before national moves. From the {model} model, the one with regions. `` | `` Les répartitions régionales méritent un test avant tout mouvement national. D'après le modèle {model}, celui qui distingue les régions. `` |
| draft | `top.regions_alike` | `` Media's share of revenue is similar in every region ({range}). `` | `` La part des médias dans le chiffre d'affaires est similaire dans toutes les régions ({range}). `` |
| draft | `top.regions_alike_sub` | `` National decisions lose little by ignoring regions. From the {model} model, the one with regions. `` | `` Les décisions nationales perdent peu à ignorer les régions. D'après le modèle {model}, celui qui distingue les régions. `` |
| draft | `top.together` | `` {names, cap} move together (weekly spend correlation above {level}). `` | `` {names, cap} évoluent ensemble (corrélation des dépenses hebdomadaires supérieure à {level}). `` |
| draft | `top.together_sub` | `` Flighting them apart is the cheapest way to sharpen {n, plural, =2 {both} other {all {n, spell}}}. ``<br>flighting: running the channels in different weeks | `` Les diffuser à des semaines différentes est le moyen le moins coûteux de préciser {n, plural, =2 {les deux} other {les {n, spell}}}. `` |
| draft | `top.tests` | `` Of {n, spell} tests run, {used, spell} {used, plural, =1 {is} other {are}} used as evidence; {aside, spell} {aside, plural, =1 {was} other {were}} set aside. `` | `` Sur {n, spell} {n, plural, one {test réalisé} other {tests réalisés}}, {used, spell} {used, plural, one {sert} other {servent}} de preuve et {aside, spell} {aside, plural, one {a été écarté} other {ont été écartés}}. `` |
| draft | `top.tests_sub` | `` The {name} test is the one the grades use; the experiments register in the appendix says why the others were set aside. `` | `` Le test {name} est celui que les niveaux utilisent ; le registre des tests, en annexe, explique pourquoi les autres ont été écartés. `` |
| draft | `top.tests_sub_none` | `` the experiments register in the appendix says why the others were set aside. `` | `` le registre des tests, en annexe, explique pourquoi les autres ont été écartés. `` |
| draft | `top.tests_cant` | `` Of {n, spell} {n, plural, one {test} other {tests}} run, {used, plural, =0 {none is} =1 {one is} other {{used, spell} are}} used as evidence, {aside, plural, =0 {none was} =1 {one was} other {{aside, spell} were}} set aside and {cant, spell} can't count. `` | `` Sur {n, spell} {n, plural, one {test réalisé} other {tests réalisés}}, {used, plural, =0 {aucun ne sert} =1 {un sert} other {{used, spell} servent}} de preuve, {aside, plural, =0 {aucun n'a été écarté} =1 {un a été écarté} other {{aside, spell} ont été écartés}} et {cant, spell} {cant, plural, one {ne peut} other {ne peuvent}} pas compter. `` |
| draft | `top.tests_cant_sub` | `` The {name} test is the one the grades use; the experiments register in the appendix says why the others aren't used. `` | `` Le test {name} est celui que les niveaux utilisent ; le registre des tests, en annexe, explique pourquoi les autres ne servent pas. `` |
| draft | `top.tests_cant_sub_none` | `` the experiments register in the appendix says why they aren't used. `` | `` le registre des tests, en annexe, explique pourquoi ils ne servent pas. `` |
| draft | `top.tests_ungraded` | `` Of {n, spell} tests run, {aside, spell} {aside, plural, =1 {was} other {were}} set aside; none is used as evidence yet, because the channels aren't graded. `` | `` Sur {n, spell} {n, plural, one {test réalisé} other {tests réalisés}}, {aside, spell} {aside, plural, one {a été écarté} other {ont été écartés}} ; aucun ne sert encore de preuve, car les canaux n'ont pas encore de niveau. `` |
| draft | `top.tests_ungraded_sub` | `` The experiments register in the appendix lists every test. `` | `` Le registre des tests, en annexe, les répertorie tous. `` |
| draft | `top.headline` | `` {n, spell, cap} things the models say, each with how far to trust it. `` | `` {n, spell, cap} constats des modèles, chacun avec son degré de confiance. `` |
| draft | `year.weeks` | `` 52 weeks to {end} ``<br>a year of data that isn't a calendar year; end is a date | `` 52 semaines au {end} `` |
| draft | `year.mid` | `` the 52 weeks to {end} ``<br>the same mid-sentence, as in: from the 52 weeks to 22 Jun 2025 | `` les 52 semaines au {end} `` |
| draft | `year.short` | `` To {end} ``<br>the same on a chart's axis or a column's heading | `` Au {end} `` |
| draft | `year.note` | `` Years are 52-week periods counted back from the last week, so none is compared on part of itself: {years}. `` | `` Les années sont des périodes de 52 semaines comptées à rebours depuis la dernière semaine, pour ne comparer aucune année incomplète : {years}. `` |
| draft | `context.kicker` | `` MARKET & BUSINESS CONTEXT `` | `` CONTEXTE DU MARCHÉ ET DE L'ACTIVITÉ `` |
| draft | `context.revenue` | `` Revenue `` | `` Chiffre d'affaires `` |
| draft | `context.spend` | `` Your media spend `` | `` Vos dépenses média `` |
| draft | `context.competitors` | `` Competitor media spend `` | `` Dépenses média des concurrents `` |
| draft | `context.price` | `` Average price index `` | `` Indice de prix moyen `` |
| draft | `context.availability` | `` On-shelf availability `` | `` Disponibilité en rayon `` |
| draft | `context.distribution` | `` Distribution ``<br>the share of stores, weighted by sales, that stock the product | `` Distribution `` |
| draft | `context.awareness` | `` Brand awareness `` | `` Notoriété de la marque `` |
| draft | `context.from_to` | `` from {a} to {b} ``<br>a chart's subtitle, such as: from 72% to 75% | `` de {a} à {b} `` |
| draft | `context.then` | `` then ``<br>between two yearly changes in a chart's subtitle: +4% then −2% | `` puis `` |
| draft | `driver.price` | `` price `` | `` le prix `` |
| draft | `driver.availability` | `` availability `` | `` la disponibilité `` |
| draft | `driver.distribution` | `` distribution ``<br>how widely stores stock the product | `` la distribution `` |
| draft | `driver.awareness` | `` awareness `` | `` la notoriété `` |
| draft | `driver.competitor_spend` | `` competitor spend `` | `` les dépenses des concurrents `` |
| draft | `driver.seasonality` | `` seasonality `` | `` la saisonnalité `` |
| draft | `context.headline` | `` Revenue {move, select, flat {was flat} up {grew {change}} other {fell {change}}} from {from} to {to}{competitors, select, true { while competitors spent {times} your media budget} other {}}{accounted, select, true {; the models account for {drivers} before crediting media} other {}}. ``<br>from and to: years; drivers: a list such as price, availability and seasonality | `` Le chiffre d'affaires {move, select, flat {est resté stable} up {a progressé de {change}} other {a reculé de {change}}} entre {from} et {to}{competitors, select, true { alors que les concurrents dépensaient {times} votre budget média} other {}}{accounted, select, true { ; les modèles isolent {drivers} avant de créditer les médias} other {}}. `` |
| draft | `context.footnote_named` | `` {measures, cap} {n, plural, one {is a revenue-weighted average} other {are revenue-weighted averages}} across regions. ``<br>measures: a list such as price and distribution | `` {measures, cap} {n, plural, one {est une moyenne} other {sont des moyennes}} entre régions, {n, plural, one {pondérée} other {pondérées}} par le chiffre d'affaires. `` |
| draft | `context.footnote` | `` Price, availability and awareness are revenue-weighted averages across regions. `` | `` Prix, disponibilité et notoriété sont des moyennes entre régions, pondérées par le chiffre d'affaires. `` |
| draft | `why_changed.banner` | `` ILLUSTRATIVE LAYOUT · values are examples, not this business · real values need the driver-contribution export `` | `` MISE EN PAGE ILLUSTRATIVE · les valeurs sont des exemples, pas cette entreprise · les vraies valeurs demandent l'export des contributions par facteur `` |
| draft | `why_changed.kicker` | `` WHY REVENUE CHANGED `` | `` POURQUOI LE CHIFFRE D'AFFAIRES A CHANGÉ `` |
| draft | `why_changed.headline` | `` Why revenue changed year on year, driver by driver. `` | `` Pourquoi le chiffre d'affaires a changé d'une année à l'autre, facteur par facteur. `` |
| draft | `why_changed.last_year` | `` Last year `` | `` Année précédente `` |
| draft | `why_changed.media` | `` Media `` | `` Médias `` |
| draft | `why_changed.price` | `` Price `` | `` Prix `` |
| draft | `why_changed.promotion` | `` Promotion `` | `` Promotion `` |
| draft | `why_changed.availability` | `` Availability `` | `` Disponibilité `` |
| draft | `why_changed.distribution` | `` Distribution `` | `` Distribution `` |
| draft | `why_changed.competitors` | `` Competitors `` | `` Concurrents `` |
| draft | `why_changed.weather` | `` Weather & holidays `` | `` Météo et jours fériés `` |
| draft | `why_changed.brand` | `` Brand health `` | `` Santé de la marque `` |
| draft | `why_changed.season` | `` Season, trend & other `` | `` Saison, tendance et autres `` |
| draft | `why_changed.this_year` | `` This year `` | `` Cette année `` |
| draft | `why_changed.built` | `` How it's built `` | `` Construction `` |
| draft | `why_changed.built_text` | `` Each driver's weekly contribution from the models, summed by year; the bars add up exactly to the change. `` | `` La contribution hebdomadaire de chaque facteur selon les modèles, additionnée par année ; la somme des barres est exactement égale à la variation. `` |
| draft | `why_changed.ranges` | `` Ranges `` | `` Intervalles `` |
| draft | `why_changed.ranges_text` | `` Every bar carries a 90% range from the models; drivers whose range crosses zero are drawn hatched. `` | `` Chaque barre porte l'intervalle à 90 % des modèles ; les facteurs dont l'intervalle passe par zéro sont hachurés. `` |
| draft | `why_changed.grades` | `` Grades `` | `` Niveaux de preuve `` |
| draft | `why_changed.grades_text` | `` Media bars carry the channel grades; control drivers carry a fit-quality flag. `` | `` Les barres des médias portent le niveau de preuve des canaux ; les facteurs de contrôle portent un indicateur de qualité d'ajustement. `` |
| draft | `why_changed.status` | `` Status `` | `` État `` |
| draft | `why_changed.status_text` | `` Needs Rapid MMM to export weekly contributions for every driver: next on the plan. `` | `` Rapid MMM doit exporter les contributions hebdomadaires de chaque facteur : prochaine étape du plan. `` |
| draft | `invest.kicker` | `` MEDIA INVESTMENT `` | `` INVESTISSEMENT MÉDIA `` |
| draft | `invest.one_year` | `` Media spend was {amount} in {year} `` | `` Les dépenses média ont atteint {amount} en {year} `` |
| draft | `invest.flat` | `` Media spend held at {amount} a year from {from} to {to} `` | `` Les dépenses média sont restées à {amount} par an entre {from} et {to} `` |
| draft | `invest.peak` | `` Media spend rose from {start} to {peak} in {peak_year}, then {eased, select, true {eased} other {rose}} {change} in {year} `` | `` Les dépenses média sont passées de {start} à {peak} en {peak_year}, puis ont {eased, select, true {reculé} other {progressé}} de {change} en {year} `` |
| draft | `invest.trend` | `` Media spend {rose, select, true {rose} other {fell}} from {start} to {end} between {from} and {to} `` | `` Les dépenses média ont {rose, select, true {progressé} other {reculé}} de {start} à {end} entre {from} et {to} `` |
| draft | `invest.top` | `` {names} {n, plural, one {takes} other {take}} {share} of it ``<br>the second clause of the headline, after media spend; it: that spend | `` {names} en {n, plural, one {représente} other {représentent}} {share} `` |
| draft | `invest.channel` | `` Channel `` | `` Canal `` |
| draft | `invest.total` | `` Total `` | `` Total `` |
| draft | `invest.versus` | `` vs {year} ``<br>a column's heading: the change against that year | `` vs {year} `` |
| draft | `invest.change` | `` Change `` | `` Variation `` |
| draft | `invest.mix_year` | `` Mix {year} ``<br>a column's heading: each channel's share of spend in that year | `` Mix {year} `` |
| draft | `invest.mix_latest` | `` Mix, latest `` | `` Mix, dernière année `` |
| draft | `invest.footnote` | `` Spend{currency, select, none {} other { in {currency},}} from the weekly data the models were fitted on. `` | `` Dépenses{currency, select, none {} other { en {currency},}} issues des données hebdomadaires sur lesquelles les modèles ont été ajustés. `` |
| draft | `returns.kicker` | `` CHANNEL RETURNS `` | `` RENDEMENT DES CANAUX `` |
| draft | `returns.short_many` | `` {n, spell} channels fall short in every model, {name} the largest{best, select, any {} none {, not graded} other {, none graded above {best}}} ``<br>best: a grade's letter, C or D | `` {n, spell} canaux restent sous le seuil dans tous les modèles, {name} étant le plus gros{best, select, any {} none {, sans niveau de preuve} other {, aucun au-dessus du niveau {best}}} `` |
| draft | `returns.neither` | `` No channel is above or below profit breakeven in every model. `` | `` Aucun canal n'est au-dessus ou au-dessous du seuil de rentabilité dans tous les modèles. `` |
| draft | `returns.revenue_breakeven` | `` revenue breakeven {value} `` | `` dépense récupérée en chiffre d'affaires {value} `` |
| draft | `returns.profit_breakeven` | `` profit breakeven {value} ({margin} margin) `` | `` seuil de rentabilité {value} (marge de {margin}) `` |
| draft | `returns.footnote` | `` Dot: each model's most likely value; line: its 90% range. Grey bar: share of media spend. `` | `` Point : valeur la plus probable de chaque modèle ; trait : son intervalle à 90 %. Barre grise : part des dépenses média. `` |
| draft | `returns.footnote_cut` | `` Ranges above {value} are cut at the edge ({names}). `` | `` Les intervalles au-delà de {value} sont coupés au bord ({names}). `` |
| draft | `map.kicker` | `` WHERE TO INVEST `` | `` OÙ INVESTIR `` |
| draft | `map.same` | `` Your largest budget{named, select, true {, {name},} other {}} is also {every, select, true {your best-looking channel} other {the channel ranked first in {k} of {n} models}}, {side, select, below {below profit breakeven} above {above profit breakeven} other {but the models don't agree on whether it clears profit breakeven}}. ``<br>named: when the text beside the chart names another channel as the highest | `` Votre plus gros budget{named, select, true {, {name},} other {}} est aussi {every, select, true {votre canal le plus prometteur} other {le canal en tête dans {k} modèles sur {n}}}, {side, select, below {sous le seuil de rentabilité} above {au-dessus du seuil de rentabilité} other {mais les modèles ne s'accordent pas pour dire s'il dépasse le seuil de rentabilité}}. `` |
| draft | `map.headline` | `` {side, select, below {Your largest budget sits below profit breakeven} above {Your largest budget sits above profit breakeven} other {The models don't agree on whether your largest budget clears profit breakeven}}; {every, select, true {your best-looking channel} other {{named, select, true {{name}, } other {}}the channel ranked first in {k} of {n} models{named, select, true {,} other {}}}} is {size, select, small {a small one} mid {a mid-sized one} other {one of the largest}}. ``<br>named: when the text beside the chart names another channel as the highest | `` {side, select, below {Votre plus gros budget se situe sous le seuil de rentabilité} above {Votre plus gros budget se situe au-dessus du seuil de rentabilité} other {Les modèles ne s'accordent pas pour dire si votre plus gros budget dépasse le seuil de rentabilité}} ; {every, select, true {votre canal le plus prometteur} other {{named, select, true {{name}, } other {}}le canal en tête dans {k} modèles sur {n}{named, select, true {,} other {}}}} est {size, select, small {un petit canal} mid {un canal de taille moyenne} other {l'un des plus gros}}. `` |
| draft | `map.no_first` | `` Your largest budget sits {below, select, true {below} other {above}} profit breakeven; the models don't agree on the strongest channel. `` | `` Votre plus gros budget se situe {below, select, true {sous le} other {au-dessus du}} seuil de rentabilité ; les modèles ne s'accordent pas sur le canal le plus fort. `` |
| draft | `map.no_first_split` | `` The models don't agree on whether your largest budget clears profit breakeven, or on the strongest channel. `` | `` Les modèles ne s'accordent ni sur le canal le plus fort, ni pour dire si votre plus gros budget dépasse le seuil de rentabilité. `` |
| draft | `map.level` | `` Your largest budget sits {below, select, true {below} other {above}} profit breakeven; no channel stands out as the strongest. ``<br>in every model the top two channels print the same return | `` Votre plus gros budget se situe {below, select, true {sous le} other {au-dessus du}} seuil de rentabilité ; aucun canal ne se détache comme le plus fort. `` |
| draft | `map.level_split` | `` The models don't agree on whether your largest budget clears profit breakeven, and no channel stands out as the strongest. `` | `` Les modèles ne s'accordent pas pour dire si votre plus gros budget dépasse le seuil de rentabilité, et aucun canal ne se détache comme le plus fort. `` |
| draft | `map.best_above` | `` {name} sits furthest above the line. `` | `` {name} est le canal le plus au-dessus de la ligne. `` |
| draft | `map.best_split` | `` {name} sits highest, above the line in {k} of {n} models. ``<br>the line: profit breakeven, on the chart | `` {name} est le plus haut, au-dessus de la ligne dans {k, plural, one {# modèle} other {# modèles}} sur {n}. `` |
| draft | `map.best_below` | `` {name} sits highest, but below the line. `` | `` {name} est le plus haut, mais sous la ligne. `` |
| draft | `map.big_below` | `` {name} holds {share} of budget below it. ``<br>it: the breakeven line | `` {name} représente {share} du budget, en dessous de la ligne. `` |
| draft | `map.big_split` | `` {name} holds {share} of budget, above the line in some models and below it in others. `` | `` {name} représente {share} du budget, au-dessus de la ligne dans certains modèles et en dessous dans d'autres. `` |
| draft | `map.pays_back` | `` PAYS BACK ``<br>on the chart, the area above profit breakeven | `` RENTABLE `` |
| draft | `map.below` | `` BELOW PROFIT BREAKEVEN ``<br>on the chart, the area below the line | `` SOUS LE SEUIL DE RENTABILITÉ `` |
| draft | `map.xlabel` | `` Spend over the period{unit} ``<br>unit: a currency in brackets with its space, or nothing | `` Dépenses sur la période{unit} `` |
| draft | `map.ylabel` | `` Revenue per {one}, middle of the models (log scale) `` | `` Chiffre d'affaires pour {one}, milieu des modèles (échelle log) `` |
| draft | `map.read` | `` How to read it `` | `` Comment lire ce graphique `` |
| draft | `map.read_text` | `` Higher is a better return per {one_more}; further right is more spend; bigger bubbles drove more revenue. `` | `` Plus haut : meilleur rendement pour chaque {spent_in, select, none {unité dépensée} other {{one}}} ; plus à droite : plus de dépenses ; bulle plus grosse : plus de chiffre d'affaires généré. `` |
| draft | `map.faded` | `` Faded bubbles are graded C or D: use them to choose tests, not to move money. Dashed outlines are D: the data can't separate them yet. `` | `` Les bulles estompées sont de niveau C ou D : elles servent à choisir les tests, pas à déplacer de l'argent. Les contours en pointillés sont de niveau D : les données ne permettent pas encore de les distinguer. `` |
| draft | `map.faded_ungraded` | `` Every bubble is faded: the channels aren't graded yet, so use them to choose tests, not to move money. `` | `` Toutes les bulles sont estompées : les canaux n'ont pas encore de niveau de preuve. Elles servent à choisir les tests, pas à déplacer de l'argent. `` |
| draft | `map.off_scale` | `` This scale starts above zero, so {names} {n, plural, one {sits} other {sit}} on the bottom edge of the chart. ``<br>beside the chart, for channels with a return of about zero or below it | `` Cette échelle commence au-dessus de zéro : {names} {n, plural, one {se trouve} other {se trouvent}} donc sur le bord inférieur du graphique. `` |
| draft | `map.so_what` | `` So what ``<br>heading: what this means for the reader | `` Ce qu'il faut retenir `` |
| draft | `map.footnote` | `` Profit breakeven {be} {margin} (setting). ``<br>margin: at a 40% margin | `` Seuil de rentabilité : {be} {margin} (paramètre). `` |
| draft | `agreement.disagree` | `` the models diverge on {names} `` | `` les modèles divergent sur {names} `` |
| draft | `agreement.outlier` | `` {model} sits apart from the other models on {names} `` | `` {model} s'écarte des autres modèles sur {names} `` |
| draft | `agreement.agree` | `` the models agree on {names} `` | `` les modèles s'accordent sur {names} `` |
| draft | `agreement.inconclusive` | `` the comparison is inconclusive on {names} `` | `` la comparaison n'est pas concluante sur {names} `` |
| draft | `agreement.tag.disagree` | `` diverge ``<br>a short tag beside a channel: its models disagree | `` divergents `` |
| draft | `agreement.tag.agree` | `` agree `` | `` d'accord `` |
| draft | `agreement.tag.inconclusive` | `` inconclusive `` | `` non concluant `` |
| draft | `agreement.tag.outlier` | `` {model} apart `` | `` {model} à part `` |
| draft | `agreement.tag.none` | `` not compared `` | `` non comparé `` |
| draft | `diverge.kicker` | `` MODELS CROSS-CHECKED `` | `` COMPARAISON DES MODÈLES `` |
| draft | `diverge.disagree` | `` {clause, cap}: {n, plural, one {the channel} other {the channels}} where a test, not a model, has to decide. ``<br>clause: the models diverge on some channels | `` {clause, cap} : {n, plural, one {un canal} other {des canaux}} où c'est à un test, et non à un modèle, de trancher. `` |
| draft | `diverge.apart` | `` {clause, cap}: a test, not a model, has to decide. `` | `` {clause, cap} : c'est à un test, et non à un modèle, de trancher. `` |
| draft | `diverge.not_graded` | `` The models' ranges weren't compared: the channels aren't graded yet. `` | `` Les intervalles des modèles n'ont pas été comparés : les canaux n'ont pas encore de niveau de preuve. `` |
| draft | `diverge.not_compared` | `` The models' ranges weren't compared on any channel. `` | `` Les intervalles des modèles n'ont été comparés sur aucun canal. `` |
| draft | `diverge.rest` | `` on the rest the comparison is inconclusive ``<br>the second clause, after the models agree on some channels | `` sur les autres, la comparaison n'est pas concluante `` |
| draft | `diverge.rest_not_run` | `` {names} {n, plural, one {wasn't} other {weren't}} compared `` | `` {names} : pas de comparaison `` |
| draft | `diverge.inconclusive` | `` The comparison is inconclusive on every channel; tests have to decide. `` | `` La comparaison n'est concluante sur aucun canal ; c'est aux tests de trancher. `` |
| draft | `diverge.why` | `` Why several models `` | `` Pourquoi plusieurs modèles `` |
| draft | `diverge.why_text` | `` Each engine makes different assumptions. Where they land close together, the answer doesn't depend on one model's quirks. `` | `` Chaque moteur part d'hypothèses différentes. Quand leurs résultats sont proches, la réponse ne dépend pas des particularités d'un seul modèle. `` |
| draft | `diverge.proof` | `` Agreement isn't proof `` | `` Un accord n'est pas une preuve `` |
| draft | `diverge.proof_text` | `` All of them can share a blind spot{flagged, select, true {: the grades flag {names} for one} other {}}. A grade rises only with evidence the models don't share, such as {second, select, true {a second kind of model} other {a test}}. ``<br>second: every model here is the same kind | `` Tous peuvent partager un angle mort{flagged, select, true { : les niveaux de preuve en signalent un pour {names}} other {}}. Un niveau ne monte qu'avec des éléments que les modèles ne partagent pas, comme {second, select, true {un deuxième type de modèle} other {un test}}. `` |
| draft | `diverge.data_changed` | `` Data note: {model}'s input was prepared from the same data with these changes: {changes}. `` | `` Note sur les données : l'entrée de {model} a été préparée à partir des mêmes données, avec ces modifications : {changes}. `` |
| draft | `diverge.data_unchecked` | `` Its record of those changes doesn't check out. `` | `` La trace de ces modifications n'a pas pu être validée. `` |
| draft | `diverge.data_rebuilt` | `` Data note: {model}'s input was rebuilt from the same data and checked. `` | `` Note sur les données : l'entrée de {model} a été reconstruite à partir des mêmes données et vérifiée. `` |
| draft | `diverge.data_unconfirmed` | `` Data note: {model}'s input was rebuilt from the same data, but the check didn't confirm the match, so {model} may have used different data from the other models. `` | `` Note sur les données : l'entrée de {model} a été reconstruite à partir des mêmes données, mais la vérification n'a pas confirmé la correspondance : {model} a pu utiliser des données différentes de celles des autres modèles. `` |
| draft | `diverge.xlabel` | `` Revenue per {one}, most likely value per model (log scale) `` | `` Chiffre d'affaires pour {one}, valeur la plus probable par modèle (échelle log) `` |
| draft | `diverge.footnote` | `` Diverge / agree / {apart, select, true {one model apart / } other {}}inconclusive: fixed rules in the grades that check the models' 90% ranges against each other. `` | `` Divergents / d'accord / {apart, select, true {un modèle à part / } other {}}non concluant : règles fixes des niveaux de preuve, qui comparent entre eux les intervalles à 90 % des modèles. `` |
| draft | `diverge.footnote_ungraded` | `` Not compared: this report has no grades yet, so the models' ranges weren't checked against each other. `` | `` Non comparé : ce rapport n'a pas encore de niveaux de preuve, les intervalles des modèles n'ont donc pas été confrontés. `` |
| draft | `curves.kicker` | `` DIMINISHING RETURNS `` | `` RENDEMENTS DÉCROISSANTS `` |
| draft | `curves.today` | `` today {amount} ``<br>on a response curve, at today's spend | `` aujourd'hui {amount} `` |
| draft | `curves.note` | `` Next {one} returns *{next}* · average {one} returns {average} ``<br>the figure between asterisks is in bold | `` {one_more} de plus : *{next}* · {one_more} en moyenne : {average} `` |
| draft | `curves.headline` | `` The next {spent_in, select, dollars {dollar of} none {unit spent on} other {{one} spent on}} {best}{tag} still returns {best_return}{two, select, true {; the next {spent_in, select, dollars {dollar of} none {unit spent on} other {{one} spent on}} {largest} returns {largest_return}} other {}}. ``<br>tag: a grade in brackets with its space, or nothing | `` {one_more} de plus sur {best}{tag} rapporte encore {best_return}{two, select, true { ; sur {largest}, {largest_return}} other {}}. `` |
| draft | `curves.xlabel` | `` Spend over the period → revenue driven `` | `` Dépenses sur la période → chiffre d'affaires généré `` |
| draft | `curves.footnote` | `` Each line is one model's response curve; the middle value across models is quoted in the headline. `` | `` Chaque ligne est la courbe de réponse d'un modèle ; le titre cite la valeur médiane des modèles. `` |
| draft | `exp.kicker` | `` EXPERIMENTS `` | `` TESTS `` |
| draft | `exp.headline` | `` A test showed {name} drives sales: revenue {fell, select, true {fell} other {rose}} {size} when {name} {dark, select, true {went dark} other {was raised}} in {region}. ``<br>went dark: the channel was switched off for the test | `` Un test a montré que {name} génère des ventes : le chiffre d'affaires a {fell, select, true {reculé} other {progressé}} de {size} quand ce canal a été {dark, select, true {coupé} other {renforcé}} en région {region}. `` |
| draft | `exp.zero` | `` The {name} test in {region} can't tell its effect from zero yet. `` | `` Le test {name} en région {region} ne permet pas encore de distinguer son effet de zéro. `` |
| draft | `exp.registered` | `` The {name} test in {region} is registered. `` | `` Le test {name} en région {region} est enregistré. `` |
| draft | `exp.side_below` | `` entirely below zero ``<br>where a test's range lies | `` entièrement sous zéro `` |
| draft | `exp.side_above` | `` entirely above zero `` | `` entièrement au-dessus de zéro `` |
| draft | `exp.side_zero` | `` includes zero `` | `` zéro inclus `` |
| draft | `exp.flagged` | `` The readout is flagged for review. `` | `` Le résultat est signalé pour vérification. `` |
| draft | `exp.flagged_drift` | `` The readout is flagged for review: the regions' revenue drifted {drift} apart in the weeks before the test. `` | `` Le résultat est signalé pour vérification : l'écart de chiffre d'affaires entre les régions a dérivé de {drift} dans les semaines précédant le test. `` |
| draft | `exp.wide` | `` The range is wide, so it confirms the direction but can't yet pin the return; a larger test would. `` | `` L'intervalle est large : il confirme le sens de l'effet, mais ne fixe pas encore le rendement ; un test plus important le ferait. `` |
| draft | `exp.no_direction` | `` The range includes zero, so the test doesn't confirm the direction yet; a larger or longer test would. `` | `` L'intervalle contient zéro : le test ne confirme pas encore le sens de l'effet ; un test plus important ou plus long le ferait. `` |
| draft | `exp.next_title` | `` RECOMMENDED NEXT · {name} `` | `` RECOMMANDÉ ENSUITE · {name} `` |
| draft | `exp.none_title` | `` NO TEST RECOMMENDED YET `` | `` AUCUN TEST RECOMMANDÉ POUR L'INSTANT `` |
| draft | `exp.none_heading` | `` {article, cap} {name} test matters most, but it is hard to read here ``<br>article is English a or an | `` Le test {name} compte le plus, mais il est difficile à lire ici `` |
| draft | `exp.none_why` | `` Why: `` | `` Pourquoi : `` |
| draft | `exp.none_limit` | `` What holds it back: `` | `` Ce qui bloque : `` |
| draft | `exp.none_try` | `` Try first: `` | `` À essayer d'abord : `` |
| draft | `exp.none_checked` | `` Also checked: `` | `` Également vérifié : `` |
| draft | `exp.none_help` | `` What would help: `` | `` Ce qui aiderait : `` |
| draft | `exp.heading_pause` | `` {design, cap} of {name} in matched regions ``<br>design: a 20-week pause | `` {name} : {design} dans des régions appariées `` |
| draft | `exp.heading_double` | `` Double {name} for {weeks} weeks in matched regions `` | `` {name} : dépenses doublées pendant {weeks} semaines dans des régions appariées `` |
| draft | `exp.heading_test` | `` Test {name} in matched regions `` | `` Tester {name} dans des régions appariées `` |
| draft | `exp.why` | `` Why this one: `` | `` Pourquoi celui-ci : `` |
| draft | `exp.why_text` | `` {share} of spend, graded {grade}, {where, select, below {below profit breakeven in every model} above {above profit breakeven in every model} other {on both sides of profit breakeven}}. `` | `` {share} des dépenses, niveau {grade}, {where, select, below {sous le seuil de rentabilité dans tous les modèles} above {au-dessus du seuil de rentabilité dans tous les modèles} other {de part et d'autre du seuil de rentabilité}}. `` |
| draft | `exp.how` | `` How: `` | `` Comment : `` |
| draft | `exp.how_design` | `` in {treated} of {regions} regions, with {article} {chance} chance of a clear answer and {alarms} false alarms, checked on {windows}. ``<br>windows: five separate past windows; article is English a or an | `` dans {treated} des {regions} régions, avec {chance} de chances d'obtenir une réponse claire et {alarms} de fausses alertes, d'après {windows}. `` |
| draft | `exp.how_unchecked` | `` its design hasn't been checked: {why}. Size it before funding it. `` | `` sa conception n'a pas été vérifiée : {why}. Le dimensionner avant de le financer. `` |
| draft | `exp.not_yet` | `` Not yet: `` | `` Pas encore : `` |
| draft | `exp.first` | `` The grade: `` | `` Le niveau : `` |
| draft | `exp.if_low` | `` If returns stay below {be} `` | `` Si le rendement reste sous {be} `` |
| draft | `exp.if_low_text` | `` trim it and re-plan with the updated models `` | `` réduire le budget et replanifier avec les modèles mis à jour `` |
| draft | `exp.if_high` | `` If returns come back higher `` | `` Si le rendement est plus élevé `` |
| draft | `exp.if_high_text` | `` keep it; the grade rises with the evidence `` | `` le conserver ; le niveau monte avec les preuves `` |
| draft | `exp.done` | `` COMPLETED · {name} {dark, select, true {GO-DARK} other {TEST}} ``<br>go-dark: a test that switches the channel off | `` TERMINÉ · {name}, {dark, select, true {TEST D'ARRÊT} other {TEST}} `` |
| draft | `exp.paused` | `` {name} paused `` | `` {name} : pause `` |
| draft | `exp.raised` | `` {name} raised `` | `` {name} : hausse `` |
| draft | `exp.control` | `` control ``<br>a region where nothing changed | `` témoin `` |
| draft | `exp.end` | `` {date}{extra, plural, =0 {} other { + {extra} wks}} ``<br>wks: weeks measured after the test ended | `` {date}{extra, plural, =0 {} other { + {extra} sem.}} `` |
| draft | `exp.versus` | `` revenue in {region} vs. the control regions `` | `` chiffre d'affaires en région {region} vs les régions témoins `` |
| draft | `exp.range_is` | `` : {side}. ``<br>follows the range in bold: 90% range −7% to −1%: entirely below zero. | ``  : {side}. `` |
| draft | `exp.readout` | `` Readout: {method}. `` | `` Lecture : {method}. `` |
| draft | `road.kicker` | `` ROADMAP `` | `` FEUILLE DE ROUTE `` |
| draft | `road.headline` | `` Three steps turn unclear answers into budget decisions within a year. `` | `` Trois étapes pour transformer les réponses incertaines en décisions budgétaires en un an. `` |
| draft | `road.grade` | `` Grade the models `` | `` Évaluer les modèles `` |
| draft | `road.test` | `` {new, select, true {New } other {}}{name} test in matched regions `` | `` {new, select, true {Nouveau test} other {Test}} {name} dans des régions appariées `` |
| draft | `road.bursts` | `` Planned spend bursts in {names} `` | `` Vagues de dépenses planifiées : {names} `` |
| draft | `road.refit_missing` | `` Fit {models} again with {names} in {m, plural, one {it} other {them}} `` | `` Réajuster {models} en y incluant {names} `` |
| draft | `road.second_model` | `` A second kind of model on the same data{some, select, true { for {names}} other {}} `` | `` Un deuxième type de modèle sur les mêmes données{some, select, true { ({names})} other {}} `` |
| draft | `road.margin` | `` Confirm the product margin `` | `` Confirmer la marge produit `` |
| draft | `road.refit` | `` Re-fit {models} with the {test, select, true {test} other {new data}} ``<br>models: the model, both models, all three models | `` Réajuster {models} avec {test, select, true {le test} other {les nouvelles données}} `` |
| draft | `road.off_peak` | `` {names, cap} in off-peak weeks `` | `` {names, cap} hors des semaines de pointe `` |
| draft | `road.design` | `` Size {new, select, true {a new} other {the}} {name} test ``<br>size: choose its regions and its length | `` Dimensionner {new, select, true {un nouveau} other {le}} test {name} `` |
| draft | `road.run` | `` Run the{new, select, true { new} other {}} {name} test if its design reaches the {target} target `` | `` Lancer le{new, select, true { nouveau} other {}} test {name} si sa conception atteint l'objectif de {target} `` |
| draft | `road.look` | `` Look for {article} {name} test that can reach the {target} target ``<br>article is English a or an | `` Chercher un test {name} capable d'atteindre l'objectif de {target} `` |
| draft | `road.run_if` | `` Run the {name} test if a design reaches it ``<br>it: the target in the step before | `` Lancer le test {name} si une conception y parvient `` |
| draft | `road.second` | `` A second channel test `` | `` Un test sur un deuxième canal `` |
| draft | `road.scenarios` | `` Scenario planning on channels graded B or better `` | `` Scénarios de budget sur les canaux de niveau B ou mieux `` |
| draft | `road.scenarios_ungraded` | `` Scenario planning on the channels the grades and tests support `` | `` Scénarios de budget sur les canaux étayés par les niveaux de preuve et les tests `` |
| draft | `road.quarterly` | `` Quarterly re-fit `` | `` Réajustement trimestriel `` |
| draft | `road.aim` | `` Aim: {aim} `` | `` Objectif : {aim} `` |
| draft | `road.aim_graded` | `` every channel graded `` | `` un niveau de preuve pour chaque canal `` |
| draft | `road.aim_compared` | `` two kinds of model compared `` | `` deux types de modèle comparés `` |
| draft | `road.aim_agreed` | `` budget decisions where the models agree `` | `` décisions budgétaires là où les modèles s'accordent `` |
| draft | `road.aim_read` | `` first test read `` | `` premier test analysé `` |
| draft | `road.aim_grade` | `` {name} {grade} → B ``<br>the grade the test should raise, and the grade it should reach | `` {name} {grade} → B `` |
| draft | `road.aim_confirm` | `` confirm {name}'s return `` | `` confirmer le rendement de {name} `` |
| draft | `road.aim_channel` | `` {name} graded `` | `` un niveau de preuve pour {name} `` |
| draft | `road.aim_unlock` | `` {n, spell} {n, plural, one {channel} other {channels}} D → C `` | `` {n, spell} {n, plural, one {canal} other {canaux}} D → C `` |
| draft | `road.aim_margin` | `` product margin confirmed `` | `` marge produit confirmée `` |
| draft | `road.aim_design` | `` a test design that reaches the {target} target ``<br>the target is an 80% chance of a clear answer | `` un test dont la conception atteint l'objectif de {target} `` |
| draft | `road.aim_decisions` | `` budget decisions on the tested channels `` | `` décisions budgétaires sur les canaux testés `` |
| draft | `road.aim_new_data` | `` budget decisions on the updated models ``<br>when no test can be recommended | `` décisions budgétaires d'après les modèles mis à jour `` |
| draft | `road.aim_most` | `` most of spend at B or better `` | `` l'essentiel des dépenses au niveau B ou mieux `` |
| draft | `road.when_1` | `` Next 90 days `` | `` 90 prochains jours `` |
| draft | `road.when_2` | `` 3–6 months `` | `` 3 à 6 mois `` |
| draft | `road.when_3` | `` 6–12 months `` | `` 6 à 12 mois `` |
| draft | `road.note` | `` Expected outcomes are goals, not promises: each grade moves only when the evidence does. `` | `` Les résultats attendus sont des objectifs, pas des promesses : un niveau ne change que si les preuves changent. `` |
| draft | `none.headline` | `` Results aren't ready yet. `` | `` Les résultats ne sont pas encore prêts. `` |
| draft | `none.eyebrow` | `` MARKETING MIX RESULTS `` | `` RÉSULTATS DU MARKETING MIX `` |
| draft | `none.line_1` | `` Results aren't ``<br>first line of the title Results aren't ready yet. | `` Les résultats ne sont `` |
| draft | `none.line_2` | `` ready *yet.* ``<br>its second line; the word between asterisks is in the accent colour | `` pas *encore prêts.* `` |
| draft | `none.subtitle` | `` No model passes the health standard, so this report shows no returns. `` | `` Aucun modèle n'atteint la norme de fiabilité : ce rapport ne montre donc aucun rendement. `` |
| draft | `none.fails` | `` Fails the shared health standard: its numbers are left out of this report. `` | `` N'atteint pas la norme de fiabilité commune : ses chiffres sont exclus de ce rapport. `` |
| draft | `none.refit` | `` Refit with more sampling, or a simpler model, then check its health again. `` | `` Réajuster avec plus d'échantillonnage, ou un modèle plus simple, puis revérifier sa fiabilité. `` |
| draft | `none.refit_regions` | `` A region in its data is missing from the model: refit it with version 0.12.3 or later, then check its health again. `` | `` Il manque au modèle une région présente dans ses données : le réajuster avec la version 0.12.3 ou une version ultérieure, puis revérifier sa fiabilité. `` |
| draft | `none.notice` | `` No model passes the health standard ({n, spell} checked), so this report shows no returns yet. `` | `` Aucun modèle n'atteint la norme de fiabilité (nombre vérifié : {n, spell}) : ce rapport ne montre donc encore aucun rendement. `` |
| draft | `none.footnote` | `` A model that fails health is never shown as a number. `` | `` Un modèle qui échoue aux contrôles de fiabilité n'est jamais présenté sous forme de chiffre. `` |
| draft | `draw.prepared_by` | `` prepared by ``<br>before the name of the person who prepared the report, on the cover | `` préparé par `` |
| draft | `draw.prepared_for` | `` prepared for ``<br>before the client's name on the cover | `` préparé pour `` |
| draft | `draw.decision` | `` THE DECISION `` | `` LA DÉCISION `` |
| draft | `draw.path` | `` WHAT WOULD HELP ``<br>heading over a question's next step, on the slide Your questions | `` CE QUI AIDERAIT `` |
| draft | `draw.series_base` | `` base ``<br>a series name in a PowerPoint chart's data sheet, as the next four | `` base `` |
| draft | `draw.series_step` | `` step ``<br>one driver's change in a waterfall chart | `` variation `` |
| draft | `draw.series_channels` | `` channels `` | `` canaux `` |
| draft | `draw.series_models` | `` models `` | `` modèles `` |
| draft | `draw.series_media` | `` media `` | `` médias `` |
| draft | `engine.hb` | `` Hierarchical Bayesian ``<br>the name of one of the models, in legends and sentences | `` Bayésien hiérarchique `` |
| draft | `ans.question.checks` | `` Did the models pass their checks? `` | `` Les modèles ont-ils passé leurs contrôles ? `` |
| draft | `ans.question.data` | `` Can the data separate this channel? `` | `` Les données permettent-elles d'isoler ce canal ? `` |
| draft | `ans.question.agreement` | `` Do the models agree? `` | `` Les modèles sont-ils d'accord ? `` |
| draft | `ans.question.test` | `` Has a test confirmed it? `` | `` Un test l'a-t-il confirmé ? `` |
| draft | `ans.word.passed` | `` Passed ``<br>answers: Did the models pass their checks? | `` Oui `` |
| draft | `ans.word.review` | `` Review ``<br>same question: the checks need a second look | `` À revoir `` |
| draft | `ans.word.failed` | `` Failed ``<br>same question | `` Non `` |
| draft | `ans.word.clear` | `` Clear ``<br>answers: Can the data separate this channel? | `` Nettement `` |
| draft | `ans.word.blurred` | `` Blurred ``<br>same question: only partly | `` En partie `` |
| draft | `ans.word.blind` | `` Blind ``<br>same question: not at all | `` Pas du tout `` |
| draft | `ans.word.agree` | `` Agree ``<br>answers: Do the models agree? | `` D'accord `` |
| draft | `ans.word.mixed` | `` Mixed ``<br>same question: partly | `` Partagés `` |
| draft | `ans.word.disagree` | `` Disagree ``<br>same question | `` En désaccord `` |
| draft | `ans.word.confirmed` | `` Confirmed ``<br>answers: Has a test confirmed it? | `` Confirmé `` |
| draft | `ans.word.no_test` | `` No test yet ``<br>same question | `` Pas encore de test `` |
| draft | `ans.word.contradicted` | `` Contradicted ``<br>same question | `` Contredit `` |
| draft | `ans.word.set_aside` | `` Set aside ``<br>same question: a test was run but isn't used | `` Écarté `` |
| draft | `ans.answer` | `` {word}: {why} ``<br>an answer and its reason: Mixed: their ranges only partly overlap | `` {word} : {why} `` |
| draft | `ans.headline` | `` {name} is graded {grade}, {word}: the four questions behind it. `` | `` {name}, niveau {grade}, {word} : les quatre questions derrière ce niveau. `` |
| draft | `ans.nothing` | `` Nothing needed. `` | `` Rien à faire. `` |
| draft | `ans.limits` | `` Each limit is a share of the channel's current spend, per quarter. `` | `` Chaque limite est une part des dépenses actuelles du canal, par trimestre. `` |
| draft | `ans.model_range` | `` {model} {range}{unit, select, true { per {one}} other {}} `` | `` {model} {range}{unit, select, true { pour {one}} other {}} `` |
| draft | `ans.against` | `` {a} against {b} ``<br>two models' ranges: Meridian 1.20–1.90 against Robyn 0.80–1.10 | `` {a} contre {b} `` |
| draft | `ans.forecast` | `` {k} of {weeks} unseen weeks ({model}) `` | `` {k} semaines non vues sur {weeks} ({model}) `` |
| draft | `ans.short.settled` | `` their estimates settled ``<br>short reasons, lower case, after an answer and a colon | `` leurs estimations sont stabilisées `` |
| draft | `ans.short.not_settled` | `` an estimate hasn't fully settled `` | `` une estimation n'est pas entièrement stabilisée `` |
| draft | `ans.short.two_answers` | `` the fit gave two different answers `` | `` l'ajustement a donné deux réponses différentes `` |
| draft | `ans.short.fit_failed` | `` the fit didn't settle `` | `` l'ajustement ne s'est pas stabilisé `` |
| draft | `ans.short.region_missing` | `` a region is missing from the model `` | `` il manque une région au modèle `` |
| draft | `ans.short.poor_forecast` | `` it forecast unseen weeks poorly `` | `` les semaines non vues ont été mal prédites `` |
| draft | `ans.short.no_range` | `` one model gives no range `` | `` un modèle ne donne pas d'intervalle `` |
| draft | `ans.short.health_failed` | `` a model failed its checks `` | `` un modèle n'a pas passé ses contrôles `` |
| draft | `ans.short.health_unknown` | `` a model's checks couldn't be run `` | `` les contrôles d'un modèle n'ont pas pu être effectués `` |
| draft | `ans.short.varies` | `` its spend varies enough to measure `` | `` ses dépenses varient assez pour être mesurées `` |
| draft | `ans.short.barely_varies` | `` its spend barely changes `` | `` ses dépenses changent à peine `` |
| draft | `ans.short.not_measured` | `` its spend changes couldn't be measured `` | `` les variations de ses dépenses n'ont pas pu être mesurées `` |
| draft | `ans.short.rarely_on_air` | `` it's rarely on air `` | `` ce canal est rarement diffusé `` |
| draft | `ans.short.data_say_little` | `` the data say little about it `` | `` les données en disent peu `` |
| draft | `ans.short.narrowing_unchecked` | `` how much the data say wasn't checked `` | `` l'apport des données n'a pas été vérifié `` |
| draft | `ans.short.same_assumption` | `` every model leans on the same assumption `` | `` tous les modèles reposent sur la même hypothèse `` |
| draft | `ans.short.ranges_agree` | `` their ranges agree `` | `` leurs intervalles concordent `` |
| draft | `ans.short.partly_overlap` | `` their ranges only partly overlap `` | `` leurs intervalles ne se recoupent qu'en partie `` |
| draft | `ans.short.too_uncertain` | `` too uncertain to compare `` | `` trop d'incertitude pour comparer `` |
| draft | `ans.short.far_apart` | `` their ranges are far apart `` | `` leurs intervalles sont très éloignés `` |
| draft | `ans.short.same_engine` | `` only one kind of model compared `` | `` un seul type de modèle comparé `` |
| draft | `ans.short.one_model` | `` only one model compared `` | `` un seul modèle comparé `` |
| draft | `ans.short.model_not_compared` | `` a model wasn't compared `` | `` un modèle n'a pas été comparé `` |
| draft | `ans.short.model_left_out` | `` a model was left out `` | `` un modèle a été exclu `` |
| draft | `ans.short.no_test` | `` no test on record `` | `` aucun test enregistré `` |
| draft | `ans.short.test_agrees` | `` a test agrees with the models `` | `` un test concorde avec les modèles `` |
| draft | `ans.short.flagged_agrees` | `` a flagged test agrees `` | `` un test signalé concorde `` |
| draft | `ans.short.imprecise` | `` a test was too imprecise `` | `` un test était trop imprécis `` |
| draft | `ans.short.no_direction` | `` the models predict no clear effect `` | `` les modèles ne prévoient aucun effet net `` |
| draft | `ans.short.contradicts` | `` a test contradicts the models `` | `` un test contredit les modèles `` |
| draft | `ans.short.planned` | `` a test is planned `` | `` un test est prévu `` |
| draft | `ans.short.effect_unchecked` | `` the test's effect wasn't checked `` | `` l'effet du test n'a pas été vérifié `` |
| draft | `ans.short.unseen_unchecked` | `` not yet checked on unseen weeks `` | `` pas encore vérifié sur des semaines non vues `` |
| draft | `ans.short.no_fit_checks` | `` its fitting checks weren't available `` | `` ses contrôles d'ajustement n'étaient pas disponibles `` |
| draft | `ans.short.data_failed` | `` the data failed a basic check `` | `` les données n'ont pas passé un contrôle de base `` |
| draft | `ans.short.cant_count` | `` the test can't count here `` | `` le test ne peut pas compter ici `` |
| draft | `ans.short.moves_with` | `` it moves with other media `` | `` ce canal évolue avec d'autres médias `` |
| draft | `ans.short.apart` | `` one model sits apart `` | `` un modèle s'écarte des autres `` |
| draft | `ans.short.setup_review` | `` the model's setup needs review `` | `` la configuration du modèle est à revoir `` |
| draft | `ans.short.start_share` | `` the starting assumptions are out of range `` | `` les hypothèses de départ sont hors limites `` |
| draft | `ans.short.baselines_differ` | `` the models' baselines differ `` | `` les niveaux de base des modèles diffèrent `` |
| draft | `ans.short.mediator` | `` a control may carry part of its effect `` | `` une variable de contrôle porte peut-être une partie de son effet `` |
| draft | `ans.short.follows_demand` | `` its spend follows demand `` | `` ses dépenses suivent la demande `` |
| draft | `ans.short.high_weeks` | `` in high-sales weeks `` | `` actif les semaines de fortes ventes `` |
| draft | `ans.short.stock_out` | `` stock-out weeks look unusual `` | `` les semaines de rupture de stock paraissent inhabituelles `` |
| draft | `ans.short.data_add_little` | `` the data add little `` | `` les données apportent peu `` |
| draft | `ans.short.wrong_target` | `` the test was aimed at the wrong figure `` | `` le test visait le mauvais chiffre `` |
| draft | `ans.short.measured_more` | `` the test may have measured more `` | `` le test a pu mesurer davantage `` |
| draft | `ans.short.partial_capture` | `` the test caught only part of the effect `` | `` le test n'a capté qu'une partie de l'effet `` |
| draft | `ans.short.couldnt_move` | `` the test couldn't move the estimate `` | `` le test n'a pas pu déplacer l'estimation `` |
| draft | `ans.short.test_shows_off` | `` a test shows the model is off `` | `` un test montre que le modèle se trompe `` |
| draft | `ans.short.weeks_chosen` | `` the test's error depends on the weeks chosen `` | `` l'erreur du test dépend des semaines choisies `` |
| draft | `ans.short.nothing` | `` nothing found against it `` | `` rien ne s'y oppose `` |
| draft | `ans.found.settled` | `` {n, plural, =1 {The model's estimate} =2 {Both models' estimates} other {All the models' estimates}} settled{seen, select, same {, and {n, plural, =1 {it} other {each}} forecast {k} of the {weeks} weeks it hadn't seen within its range} each {, and forecast {list} within their ranges} other {}} ``<br>clauses under What we found, joined with semicolons; the first gets a capital | `` {n, plural, =1 {L'estimation du modèle est stabilisée} =2 {Les estimations des deux modèles sont stabilisées} other {Les estimations de tous les modèles sont stabilisées}}{seen, select, same {, et {n, plural, =1 {il a} other {chacun a}} prédit dans son intervalle {k} des {weeks} semaines qu'il n'avait pas vues} each {, et leurs prévisions tombent dans leurs intervalles pour {list}} other {}} `` |
| draft | `ans.found.not_settled` | `` a model's estimate hasn't fully settled `` | `` l'estimation d'un modèle n'est pas entièrement stabilisée `` |
| draft | `ans.found.two_answers` | `` the model's fit split between two different answers `` | `` l'ajustement du modèle s'est partagé entre deux réponses différentes `` |
| draft | `ans.found.fit_failed` | `` the model's estimate didn't settle `` | `` l'estimation du modèle ne s'est pas stabilisée `` |
| draft | `ans.found.region_missing` | `` the model is missing a region that is in the data `` | `` il manque au modèle une région présente dans les données `` |
| draft | `ans.found.poor_forecast` | `` it didn't forecast weeks the model hadn't seen well `` | `` les semaines que le modèle n'avait pas vues ont été mal prédites `` |
| draft | `ans.found.robyn` | `` Robyn reports a spread across candidate models rather than a 90% range, so its figures can only show direction `` | `` Robyn indique un écart entre modèles candidats et non un intervalle à 90 % : ses chiffres ne peuvent donc montrer qu'une direction `` |
| draft | `ans.found.health_failed` | `` the model failed its health checks `` | `` le modèle n'a pas passé ses contrôles de fiabilité `` |
| draft | `ans.found.health_unknown` | `` the model's health checks couldn't be run `` | `` les contrôles de fiabilité du modèle n'ont pas pu être effectués `` |
| draft | `ans.found.varies` | `` its spend varies enough to measure `` | `` ses dépenses varient assez pour être mesurées `` |
| draft | `ans.found.varies_by_week` | `` spend varies {span} from week to week while on air `` | `` ses dépenses varient de {span} d'une semaine de diffusion à l'autre `` |
| draft | `ans.found.barely_varies_week` | `` its spend barely varies from week to week while on air `` | `` ses dépenses varient à peine d'une semaine de diffusion à l'autre `` |
| draft | `ans.found.varies_by` | `` spend varies {span} within a region `` | `` ses dépenses varient de {span} au sein d'une région `` |
| draft | `ans.found.narrowed_by` | `` the data narrowed the models' starting range by {span} `` | `` les données ont resserré l'intervalle de départ des modèles de {span} `` |
| draft | `ans.found.barely_varies` | `` its spend barely varies within regions `` | `` ses dépenses varient à peine au sein des régions `` |
| draft | `ans.found.not_measured` | `` how much its spend varies couldn't be measured `` | `` la variation de ses dépenses n'a pas pu être mesurée `` |
| draft | `ans.found.rarely_on_air` | `` rarely on air `` | `` canal rarement diffusé `` |
| draft | `ans.found.on_air_only` | `` on air in only {share} of weeks `` | `` diffusion dans seulement {share} des semaines `` |
| draft | `ans.found.on_air_always` | `` on air every week `` | `` diffusion chaque semaine `` |
| draft | `ans.found.on_air` | `` on air in {share} of weeks `` | `` diffusion dans {share} des semaines `` |
| draft | `ans.found.not_narrowed` | `` the data didn't narrow the starting range `` | `` les données n'ont pas resserré l'intervalle de départ `` |
| draft | `ans.found.narrowed` | `` the data narrowed the starting range by only {span}{none, select, true {, or not at all} other {}} `` | `` les données n'ont resserré l'intervalle de départ que de {span}{none, select, true {, voire pas du tout} other {}} `` |
| draft | `ans.found.narrowing_unchecked` | `` how far the data narrowed the starting range wasn't checked `` | `` nous n'avons pas vérifié à quel point les données ont resserré l'intervalle de départ `` |
| draft | `ans.found.same_assumption` | `` every model relies on the same assumption here, so their agreement doesn't confirm the result `` | `` tous les modèles reposent ici sur la même hypothèse : leur accord ne confirme donc pas le résultat `` |
| draft | `ans.found.ranges_agree` | `` {ranges}: the ranges agree `` | `` {ranges} : les intervalles concordent `` |
| draft | `ans.found.partly_overlap` | `` {ranges}: the ranges overlap only partly `` | `` {ranges} : les intervalles ne se recoupent qu'en partie `` |
| draft | `ans.found.far_apart` | `` {ranges}: the ranges are too far apart to agree `` | `` {ranges} : les intervalles sont trop éloignés pour concorder `` |
| draft | `ans.found.wide` | `` {who, select, each {Each model's range is wider than its estimate itself} one {{models}'s range is wider than its estimate itself} other {The ranges of {models} are wider than their estimates}} ({ranges}), so the models are too unsure to compare `` | `` {who, select, each {L'intervalle de chaque modèle est plus large que son estimation} one {L'intervalle de {models} est plus large que son estimation} other {Les intervalles de {models} sont plus larges que leurs estimations}} ({ranges}) : les modèles sont donc trop incertains pour être comparés `` |
| draft | `ans.found.overlap` | `` {ranges}: they overlap by {share} of the narrower range; agreeing needs half `` | `` {ranges} : ils se recoupent sur {share} de l'intervalle le plus étroit ; il en faut la moitié pour parler d'accord `` |
| draft | `ans.found.outlier` | `` {ranges}: {model} sits apart from the others `` | `` {ranges} : {model} s'écarte des autres `` |
| draft | `ans.found.same_engine` | `` every model that passed its checks is the same kind of model, so there was nothing independent to compare it with `` | `` tous les modèles qui ont passé leurs contrôles sont du même type : il n'y avait donc aucun modèle indépendant auquel les comparer `` |
| draft | `ans.found.one_model` | `` only one model passed its checks, so there was nothing to compare it with `` | `` un seul modèle a passé ses contrôles : il n'y avait donc rien à quoi le comparer `` |
| draft | `ans.found.failed_not_compared` | `` this model failed its health checks, so it wasn't compared with the others `` | `` ce modèle n'a pas passé ses contrôles de fiabilité : il n'a donc pas été comparé aux autres `` |
| draft | `ans.found.unknown_not_compared` | `` this model's health checks couldn't be run, so it wasn't compared with the others `` | `` les contrôles de fiabilité de ce modèle n'ont pas pu être effectués : il n'a donc pas été comparé aux autres `` |
| draft | `ans.found.left_out_ceiling` | `` one model was left out of this channel's grade, so the grade stays at most B `` | `` un modèle a été exclu du niveau de ce canal : le niveau ne dépasse donc pas B `` |
| draft | `ans.found.no_test` | `` No test has measured {name} yet `` | `` Aucun test n'a encore mesuré {name} `` |
| draft | `ans.found.test_agrees` | `` a test agrees with the models `` | `` un test concorde avec les modèles `` |
| draft | `ans.found.calibrated` | `` the models were adjusted to that test, so the match isn't independent `` | `` les modèles ont été ajustés sur ce test : la concordance n'est donc pas indépendante `` |
| draft | `ans.found.flagged_agrees` | `` a test agrees with the models, but its result was flagged `` | `` un test concorde avec les modèles, mais son résultat a été signalé `` |
| draft | `ans.found.imprecise` | `` a test was run, but its result is too imprecise to confirm the models `` | `` un test a été réalisé, mais son résultat est trop imprécis pour confirmer les modèles `` |
| draft | `ans.found.no_direction` | `` a test gave a clear result, but the models predict no clear effect for it `` | `` un test a donné un résultat net, mais les modèles ne prévoient aucun effet net pour ce test `` |
| draft | `ans.found.still_no_direction` | `` a test gave a clear result, but the models, even after being adjusted to it, predict no clear effect for it `` | `` un test a donné un résultat net, mais les modèles, même ajustés sur ce test, ne prévoient aucun effet net pour ce test `` |
| draft | `ans.found.contradicts` | `` a validated test contradicts the models, so the test result takes precedence `` | `` un test validé contredit les modèles : c'est donc le résultat du test qui prime `` |
| draft | `ans.found.planned` | `` a test is planned and has no result yet `` | `` un test est prévu et n'a pas encore de résultat `` |
| draft | `ans.found.effect_no_channel` | `` the models were adjusted to a test, but the version fitted without it doesn't include this channel, so we couldn't check whether the test changed the estimate `` | `` les modèles ont été ajustés sur un test, mais la version ajustée sans lui n'inclut pas ce canal : nous n'avons donc pas pu vérifier si le test a modifié l'estimation `` |
| draft | `ans.found.effect_unchecked` | `` the models were adjusted to a test, but the version fitted without it wasn't available, so we couldn't check whether the test changed the estimate `` | `` les modèles ont été ajustés sur un test, mais la version ajustée sans lui n'était pas disponible : nous n'avons donc pas pu vérifier si le test a modifié l'estimation `` |
| draft | `ans.found.set_aside` | `` Test {test} wasn't used to adjust the models{zero, select, true {. Its result's 90% range includes zero} other {}} ``<br>test: its reference, such as T-2025-03 | `` Le test {test} n'a pas servi à ajuster les modèles{zero, select, true {. L'intervalle à 90 % de son résultat contient zéro} other {}} `` |
| draft | `ans.found.no_holdout` | `` the models were fitted on every week, so none were left out to check their forecasts `` | `` les modèles ont été ajustés sur toutes les semaines : il n'en restait donc aucune pour vérifier leurs prévisions `` |
| draft | `ans.found.no_forecast` | `` the models' results don't include a forecast for weeks they didn't see, so their forecasts weren't checked `` | `` les résultats des modèles ne contiennent pas de prévision pour les semaines qu'ils n'ont pas vues : leurs prévisions n'ont donc pas été vérifiées `` |
| draft | `ans.found.not_checked` | `` the models' forecasts for weeks they didn't see weren't checked `` | `` les prévisions des modèles pour les semaines qu'ils n'ont pas vues n'ont pas été vérifiées `` |
| draft | `ans.found.no_fit_checks` | `` the model's fitting checks weren't available, so we can't confirm its estimate settled `` | `` les contrôles d'ajustement du modèle n'étaient pas disponibles : nous ne pouvons donc pas confirmer que son estimation est stabilisée `` |
| draft | `ans.found.data_failed` | `` the data failed a basic check (such as repeated or missing weeks, or too short a history), so no result can be relied on until the data are fixed and the models refitted `` | `` les données n'ont pas passé un contrôle de base (semaines répétées ou manquantes, ou historique trop court) : aucun résultat n'est fiable tant que les données ne sont pas corrigées et les modèles réajustés `` |
| draft | `ans.found.other_data` | `` one model was fitted on a differently prepared version of the data, so it wasn't compared with the others `` | `` un modèle a été ajusté sur une version des données préparée différemment : il n'a donc pas été comparé aux autres `` |
| draft | `ans.found.left_out` | `` one model was left out of this channel by the analyst `` | `` l'analyste a exclu un modèle pour ce canal `` |
| draft | `ans.found.cant_count` | `` a test was run, but its result can't count here `` | `` un test a été réalisé, mais son résultat ne peut pas compter ici `` |
| draft | `ans.found.pairs` | `` its spend moves with {names} `` | `` ses dépenses évoluent avec {names} `` |
| draft | `ans.found.start_share` | `` {n, plural, one {the model's} other {the models'}} starting assumptions put media at {lo} to {hi} of revenue, and this check accepts {low} to {high} `` | `` les hypothèses de départ {n, plural, one {du modèle} other {des modèles}} attribuent aux médias de {lo} à {hi} du chiffre d'affaires, alors que cette vérification accepte de {low} à {high} `` |
| draft | `ans.found.baselines_differ` | `` the models' baselines move at different speeds, so they split the credit differently `` | `` les niveaux de base des modèles évoluent à des vitesses différentes : ils répartissent donc les effets différemment `` |
| draft | `ans.found.pinned_carryover` | `` a starting assumption about how long its effect lasts holds the estimate at its limit `` | `` une hypothèse de départ sur la durée de son effet retient l'estimation à sa limite `` |
| draft | `ans.found.level_tradeoff` | `` the model's national baseline and its regions trade a constant level, so its estimate isn't settled `` | `` le niveau de base national du modèle et ses régions s'échangent un niveau constant : son estimation n'est donc pas stabilisée `` |
| draft | `ans.found.region_markers` | `` one-region markers in the data act as extra baselines in the model `` | `` des marqueurs propres à une région dans les données agissent comme des niveaux de base supplémentaires dans le modèle `` |
| draft | `ans.found.raw_control` | `` a control in raw units acts as a second baseline in the model `` | `` une variable de contrôle en unités brutes agit comme un second niveau de base dans le modèle `` |
| draft | `ans.found.swap_brand` | `` channels bought together trade a slow brand effect between them `` | `` des canaux achetés ensemble s'échangent un effet de marque lent `` |
| draft | `ans.found.mediator` | `` a control in the models may sit between media and sales, taking part of the media's effect `` | `` une variable de contrôle des modèles se situe peut-être entre les médias et les ventes, et prend une partie de l'effet des médias `` |
| draft | `ans.found.follows_demand` | `` its spend follows demand, so it may be over-credited `` | `` ses dépenses suivent la demande : son effet est donc peut-être surestimé `` |
| draft | `ans.found.high_weeks` | `` its flights fall in high-sales weeks ``<br>flights: the weeks a channel runs | `` ses vagues tombent pendant les semaines de fortes ventes `` |
| draft | `ans.found.alongside` | `` it airs alongside other channels too closely for their effects to be separated `` | `` ce canal est diffusé trop étroitement avec d'autres pour que leurs effets soient séparés `` |
| draft | `ans.found.stock_out` | `` weeks when stock ran out look like unusual weeks to the checks `` | `` les semaines de rupture de stock paraissent inhabituelles aux contrôles `` |
| draft | `ans.found.wider_than_start` | `` the models' range is wider than their starting range `` | `` l'intervalle des modèles est plus large que leur intervalle de départ `` |
| draft | `ans.found.wrong_target` | `` the test was compared with the channel's full switch-off return, not with what the test itself measured `` | `` le test a été comparé au rendement d'un arrêt complet du canal, et non à ce que le test lui-même a mesuré `` |
| draft | `ans.found.measured_more` | `` it may have measured more than {name}'s own effect ``<br>it: a test; joined to the clause before with and | `` ce test a pu mesurer plus que l'effet propre de {name} `` |
| draft | `ans.found.measured_more_alone` | `` a test on {name} may have measured more than {name}'s own effect `` | `` un test sur {name} a pu mesurer plus que l'effet propre de {name} `` |
| draft | `ans.found.partial_capture` | `` a short pause catches only part of a channel whose effect lasts `` | `` une pause courte ne capte qu'une partie d'un canal dont l'effet dure `` |
| draft | `ans.found.couldnt_move` | `` the test result couldn't outweigh the models' other evidence `` | `` le résultat du test n'a pas pu l'emporter sur les autres éléments des modèles `` |
| draft | `ans.found.test_shows_off` | `` the model passed its checks, but a test shows it's off `` | `` le modèle a passé ses contrôles, mais un test montre qu'il se trompe `` |
| draft | `ans.found.weeks_chosen` | `` the test's error depends on which past weeks were used to measure it `` | `` l'erreur du test dépend des semaines passées utilisées pour la mesurer `` |
| draft | `ans.found.nothing` | `` nothing was found against it `` | `` rien ne s'y oppose `` |
| draft | `ans.act.vary_time` | `` vary its spend more over time `` | `` faire varier davantage ses dépenses dans le temps `` |
| draft | `ans.act.vary` | `` vary its spend more, by region or over time ``<br>actions, lower case and with no full stop, after Next step and a colon; several can be joined | `` faire varier davantage ses dépenses, par région ou dans le temps `` |
| draft | `ans.act.proxy` | `` add a measure of demand to the models `` | `` ajouter une mesure de la demande aux modèles `` |
| draft | `ans.act.setup` | `` review the model's setup and refit it `` | `` revoir la configuration du modèle et le réajuster `` |
| draft | `ans.act.start` | `` refit the model with starting assumptions based on each channel's return `` | `` réajuster le modèle avec des hypothèses de départ fondées sur le rendement de chaque canal `` |
| draft | `ans.act.start_kept` | `` none yet. The model already has the recommended starting assumptions, and at this level of media spend they don't pass this check ``<br>after Next step: nothing raises the grade yet, and why | `` aucune pour l'instant. Le modèle a déjà les hypothèses de départ recommandées et, à ce niveau de dépenses médias, elles ne passent pas cette vérification `` |
| draft | `ans.act.start_either` | `` none yet. At this level of media spend, the recommended starting assumptions don't pass this check either ``<br>after Next step: nothing raises the grade yet, and why | `` aucune pour l'instant. À ce niveau de dépenses médias, les hypothèses de départ recommandées ne passent pas non plus cette vérification `` |
| draft | `ans.act.start_count` | `` none yet. There are no recommended starting assumptions for a count, such as orders ``<br>after Next step: nothing raises the grade yet, and why | `` aucune pour l'instant. Il n'y a pas encore d'hypothèses de départ recommandées pour une quantité, comme des commandes `` |
| draft | `ans.act.geo_test` | `` run a geo test on {name} `` | `` lancer un test géographique sur {name} `` |
| draft | `ans.act.run_test` | `` run a test `` | `` lancer un test `` |
| draft | `ans.act.check_test` | `` check the test's design, then rerun it `` | `` vérifier la conception du test, puis le relancer `` |
| draft | `ans.act.set_aside` | `` re-read or rerun the set-aside test, or run a new geo test on {name} `` | `` relire ou relancer le test écarté, ou lancer un nouveau test géographique sur {name} `` |
| draft | `ans.act.refit_longer` | `` refit the model and let it settle for longer `` | `` réajuster le modèle en lui laissant plus de temps pour se stabiliser `` |
| draft | `ans.act.refit` | `` refit the model before using it `` | `` réajuster le modèle avant de l'utiliser `` |
| draft | `ans.act.review_baseline` | `` review the model's baseline and controls, then refit it `` | `` revoir le niveau de base et les variables de contrôle du modèle, puis le réajuster `` |
| draft | `ans.act.add_ranged_model` | `` add a model that gives a 90% range `` | `` ajouter un modèle qui donne un intervalle à 90 % `` |
| draft | `ans.act.fix_model` | `` fix or refit the model before using it `` | `` corriger ou réajuster le modèle avant de l'utiliser `` |
| draft | `ans.act.rerun_health` | `` rerun the model's health checks `` | `` relancer les contrôles de fiabilité du modèle `` |
| draft | `ans.act.save_starting_ranges` | `` save the models' starting ranges, so this can be checked `` | `` enregistrer les intervalles de départ des modèles, pour permettre cette vérification `` |
| draft | `ans.act.second_model` | `` fit a second kind of model on the same data `` | `` ajuster un deuxième type de modèle sur les mêmes données `` |
| draft | `ans.act.fix_before_comparing` | `` fix or refit the model before comparing it `` | `` corriger ou réajuster le modèle avant de le comparer `` |
| draft | `ans.act.bring_back` | `` bring the model back once its reason no longer holds `` | `` réintégrer le modèle quand la raison de son exclusion aura disparu `` |
| draft | `ans.act.clean_rerun` | `` rerun the test with a clean design `` | `` relancer le test avec une conception saine `` |
| draft | `ans.act.precise_rerun` | `` rerun the test for longer, in more regions or with a bigger spend change `` | `` relancer le test plus longtemps, dans plus de régions ou avec un changement de dépenses plus fort `` |
| draft | `ans.act.use_test` | `` adjust the models to the test `` | `` ajuster les modèles sur le test `` |
| draft | `ans.act.adjust_or_refit` | `` adjust the models to the test, or refit them, before using this figure `` | `` ajuster les modèles sur le test, ou les réajuster, avant d'utiliser ce chiffre `` |
| draft | `ans.act.read_test` | `` read the test when it ends `` | `` analyser le test quand il sera terminé `` |
| draft | `ans.act.refit_with_channel` | `` fit the version without the test again, with this channel `` | `` ajuster à nouveau la version sans le test, avec ce canal `` |
| draft | `ans.act.compare_before_test` | `` compare with the models fitted before the test was used `` | `` comparer avec les modèles ajustés avant l'utilisation du test `` |
| draft | `ans.act.leave_out_weeks` | `` refit leaving out the last weeks, and check the forecast for them `` | `` réajuster en excluant les dernières semaines, et vérifier la prévision pour ces semaines `` |
| draft | `ans.act.check_fit` | `` check the model's fit before relying on it `` | `` vérifier l'ajustement du modèle avant de s'y fier `` |
| draft | `ans.act.fix_data` | `` fix the data and refit the models `` | `` corriger les données et réajuster les modèles `` |
| draft | `ans.act.same_file` | `` fit the models on the same data file `` | `` ajuster les modèles sur le même fichier de données `` |
| draft | `ans.act.bring_back_later` | `` bring the model back once the reason no longer holds `` | `` réintégrer le modèle une fois la raison de son exclusion disparue `` |
| draft | `ans.act.off_peak` | `` run flights in off-peak weeks `` | `` diffuser des vagues hors des semaines de pointe `` |
| draft | `ans.act.compare_prediction` | `` compare the test with each model's prediction of it `` | `` comparer le test à la prédiction qu'en fait chaque modèle `` |
| draft | `ans.act.cool_down` | `` measure through a cool-down after the test `` | `` prolonger la mesure après la fin du test `` |
| draft | `ans.act.adjust_to_test` | `` adjust the models to the test before using this figure `` | `` ajuster les modèles sur le test avant d'utiliser ce chiffre `` |
| draft | `ans.or_test` | `` {action}, or run a test `` | `` {action}, ou lancer un test `` |
| draft | `ans.why.settle` | `` settle which model is closer ``<br>a purpose, after: It would | `` déterminer quel modèle est le plus proche `` |
| draft | `ans.why.confirm` | `` confirm the return `` | `` confirmer le rendement `` |
| draft | `ans.why.confirm_it` | `` confirm it `` | `` le confirmer `` |
| draft | `ans.why.settle_effect` | `` settle which way the effect goes ``<br>a purpose, after: It would | `` déterminer le sens de l'effet `` |
| draft | `ans.next_step` | `` Next step: `` | `` Prochaine étape : `` |
| draft | `ans.start_with` | `` Start with: `` | `` Commencer par : `` |
| draft | `ans.also_needed` | `` Also needed: `` | `` Également nécessaire : `` |
| draft | `ans.lead` | `` {action}{why, select, true {. It would {purposes}} other {}}. `` | `` {action}{why, select, true {. Cela permettrait de {purposes}} other {}}. `` |
| draft | `ans.also` | `` {action}{why, select, true {, to {purposes}} other {}} `` | `` {action}{why, select, true {, pour {purposes}} other {}} `` |
| draft | `ans.stop` | `` {text}. `` | `` {text}. `` |
| draft | `ans.buy.A` | `` Move up to {pct} per quarter {default, select, true {(default)} other {(your limit)}}, in the direction the models agree on. `` | `` Bouger jusqu'à {pct} par trimestre {default, select, true {(par défaut)} other {(votre limite)}}, dans le sens sur lequel les modèles s'accordent. `` |
| draft | `ans.buy.B` | `` Move up to {pct} per quarter {default, select, true {(default)} other {(your limit)}}, in steps, or {more} to unlock more. ``<br>more: an action, such as run a test | `` Bouger jusqu'à {pct} par trimestre {default, select, true {(par défaut)} other {(votre limite)}}, par étapes. Pour aller plus loin : {more}. `` |
| draft | `ans.buy.C` | `` Move spend at most {pct} per quarter {default, select, true {(default)} other {(your limit)}} until the next step is done. `` | `` Bouger au plus {pct} des dépenses par trimestre {default, select, true {(par défaut)} other {(votre limite)}} tant que la prochaine étape n'est pas faite. `` |
| draft | `ans.buy.D` | `` Don't move spend on this figure: fix the model or the data first. `` | `` Ne pas déplacer de dépenses sur la base de ce chiffre : corriger d'abord le modèle ou les données. `` |
| draft | `ans.buy.no_step` | `` Don't move spend on this figure. `` | `` Ne pas déplacer de dépenses sur la base de ce chiffre. `` |
| draft | `ans.grade_line` | `` Grade {grade}, {word}. `` | `` Niveau {grade}, {word}. `` |
| draft | `ans.col_question` | `` Question `` | `` Question `` |
| draft | `ans.col_answer` | `` Answer `` | `` Réponse `` |
| draft | `ans.col_found` | `` What we found `` | `` Ce que nous avons constaté `` |
| draft | `ans.col_fix` | `` What would settle it `` | `` Ce qui permettrait de trancher `` |
| draft | `design.go_dark` | `` go dark ``<br>a kind of test, after the channel's name: the channel is switched off | `` arrêt `` |
| draft | `design.scale_up` | `` scale up ``<br>a kind of test: more is spent on the channel | `` renforcement `` |
| draft | `design.creative_swap` | `` creative swap ``<br>a kind of test: one advertisement is replaced by another | `` changement de création `` |
| draft | `design.factorial` | `` factorial ``<br>a kind of test: two channels are changed separately and together | `` test factoriel `` |
| draft | `theme.brand_story` | `` brand story ``<br>a kind of advertising message | `` histoire de marque `` |
| draft | `theme.offer_led` | `` offer-led ``<br>a kind of advertising message: built on a price or an offer | `` axé sur l'offre `` |
| draft | `health.status.PASS` | `` PASS `` | `` OK `` |
| draft | `health.status.REVIEW` | `` REVIEW `` | `` À REVOIR `` |
| draft | `health.status.FAIL` | `` FAIL `` | `` ÉCHEC `` |
| draft | `health.verdict.PASS` | `` Healthy `` | `` Fiable `` |
| draft | `health.verdict.REVIEW` | `` Usable with caution `` | `` Utilisable avec prudence `` |
| draft | `note.funnel` | `` Funnel split: spend divided by each channel's historical funnel shares (media detail), not measured by the models. `` | `` Répartition par étape du funnel : dépenses réparties selon les parts historiques de chaque canal (détail média), et non mesurées par les modèles. `` |
| draft | `note.regions` | `` Regional split: spend divided by each channel's historical regional shares (weekly data), not measured by the models. `` | `` Répartition par région : dépenses réparties selon les parts historiques de chaque canal (données hebdomadaires), et non mesurées par les modèles. `` |
| draft | `note.one_engine` | `` Regional figures come from {model}, the one engine here that exports regions; its regional effects are partially pooled toward each channel's national effect. `` | `` Les chiffres régionaux viennent de {model}, le seul moteur ici qui exporte les régions ; ses effets régionaux sont en partie rapprochés de l'effet national de chaque canal. `` |
| draft | `note.breakeven` | `` Profit breakeven {margin}. ``<br>margin: at a 40% margin | `` Seuil de rentabilité {margin}. `` |
| draft | `note.breakeven_value` | `` Profit breakeven {be} per {one} {margin}. `` | `` Seuil de rentabilité : {be} pour {one} {margin}. `` |
| draft | `a0.kicker` | `` APPENDIX `` | `` ANNEXE `` |
| draft | `a0.headline` | `` The detail behind the answers `` | `` Le détail derrière les réponses `` |
| draft | `a0.sub` | `` Data, model health and method, for the analytics team. `` | `` Données, fiabilité des modèles et méthode, pour l'équipe d'analyse. `` |

## Numbers, dates and lists

| | Key | English | Français |
|---|---|---|---|
| draft | `fmt.about` | `` about {amount} ``<br>an amount of money, or a range of amounts | `` environ {amount} `` |
| draft | `fmt.about_cents` | `` about {cents} cents ``<br>under one dollar; {amount} is the same figure as 0.43 with the currency | `` environ {amount} `` |
| draft | `fmt.one` | `` {spent_in, select, none {unit spent} other {{one_back}}} ``<br>what a return is measured on, as in: 2.40 per $1 (or per €1); spent_in is none when no model names a currency; one_back: $1 or €1 | `` {spent_in, select, none {1 unité dépensée} other {{one_back}}} `` |
| draft | `fmt.one_more` | `` {spent_in, select, dollars {dollar} none {unit spent} other {{one_back}}} ``<br>as in: the next dollar, the next €1 | `` {spent_in, select, none {1 unité} other {{one_back}}} `` |
| draft | `fmt.all_models` | `` {n, plural, =1 {the model} =2 {both models} other {all {n, spell} models}} `` | `` {n, plural, =1 {le modèle} =2 {les deux modèles} other {les {n, spell} modèles}} `` |
| draft | `fmt.all_regions` | `` {n, plural, =1 {the region} =2 {both regions} other {all {n, spell} regions}} `` | `` {n, plural, =1 {la région} =2 {les deux régions} other {les {n, spell} régions}} `` |
| draft | `names.and_more` | `` {n, spell} channels, including {a} and {b}, ``<br>stands for a long list of channels mid-sentence; the closing comma belongs to it | `` {n, spell} canaux (dont {a} et {b}) `` |
| draft | `lift.range` | `` {level} range {lo} to {hi} ``<br>a test's result: 90% range −7.2% to −1.1% | `` intervalle à {level} : {lo} à {hi} `` |
| draft | `lift.span` | `` {lo} to {hi} ``<br>the same range without its level | `` {lo} à {hi} `` |
| draft | `review.none` | `` Machine translation, not yet reviewed by a native speaker ``<br>review.*: at the foot of every slide and of the dashboard; never shown in English | `` Traduction automatique, pas encore relue par un locuteur natif `` |
| draft | `review.some` | `` Machine translation, {done} of {of} texts reviewed by a native speaker `` | `` Traduction automatique, {done} textes sur {of} relus par un locuteur natif `` |
| draft | `review.all` | `` Translation reviewed by a native speaker `` | `` Traduction relue par un locuteur natif `` |
| draft | `written.demo` | `` Demonstration on synthetic data · Rapid MMM ``<br>written.*: the sample businesses' own footer | `` Démonstration sur des données synthétiques · Rapid MMM `` |
| draft | `written.demo_exports` | `` Demonstration on made-up exports · Rapid MMM `` | `` Démonstration sur des exports fictifs · Rapid MMM `` |
| draft | `written.did` | `` difference in differences ``<br>the method a test was read with; follows exp.readout | `` différence de différences `` |
| draft | `label.colon` | `` {label}: `` | `` {label} : `` |
| draft | `label.region` | `` Region `` | `` Région `` |
| draft | `label.revenue` | `` Revenue `` | `` Chiffre d'affaires `` |
| draft | `label.media_share` | `` Media share of revenue `` | `` Part des médias dans le CA `` |
| draft | `label.per_unit` | `` Revenue per {one} `` | `` CA pour {one} `` |
| draft | `label.versus` | `` {change} vs {amount} `` | `` {change} vs {amount} `` |
| draft | `label.of_media` | `` {share} of media `` | `` {share} des dépenses média `` |
| draft | `label.test` | `` {names} {type} ``<br>a test's name: TV go dark | `` {names} : {type} `` |
| draft | `label.national` | `` national {value} ``<br>the national figure, for comparison under a region's | `` national {value} `` |
| draft | `channel.tv` | `` TV ``<br>the channel.* texts are the usual names of advertising channels, as a report writes them in labels | `` TV `` |
| draft | `channel.search` | `` Search `` | `` Recherche `` |
| draft | `channel.paid_search` | `` Paid search `` | `` Recherche payante `` |
| draft | `channel.brand_search` | `` Brand search ``<br>search ads on the brand's own name | `` Recherche de marque `` |
| draft | `channel.generic_search` | `` Generic search `` | `` Recherche générique `` |
| draft | `channel.shopping` | `` Shopping ``<br>product ads in search results | `` Shopping `` |
| draft | `channel.social` | `` Social `` | `` Social `` |
| draft | `channel.paid_social` | `` Paid social `` | `` Social payant `` |
| draft | `channel.online_video` | `` Online video `` | `` Vidéo en ligne `` |
| draft | `channel.streaming_video` | `` Streaming video `` | `` Vidéo en streaming `` |
| draft | `channel.video` | `` Video `` | `` Vidéo `` |
| draft | `channel.display` | `` Display `` | `` Display `` |
| draft | `channel.programmatic` | `` Programmatic `` | `` Programmatique `` |
| draft | `channel.audio` | `` Audio `` | `` Audio `` |
| draft | `channel.radio` | `` Radio `` | `` Radio `` |
| draft | `channel.print` | `` Print `` | `` Presse `` |
| draft | `channel.radio_print` | `` Radio & print `` | `` Radio/presse `` |
| draft | `channel.newspapers` | `` Newspapers `` | `` Journaux `` |
| draft | `channel.magazines` | `` Magazines `` | `` Magazines `` |
| draft | `channel.out_of_home` | `` Out of home `` | `` Affichage `` |
| draft | `channel.cinema` | `` Cinema `` | `` Cinéma `` |
| draft | `channel.influencer` | `` Influencer `` | `` Influence `` |
| draft | `channel.influencers` | `` Influencers `` | `` Influenceurs `` |
| draft | `channel.affiliates` | `` Affiliates `` | `` Affiliation `` |
| draft | `channel.email` | `` Email `` | `` E-mail `` |
| draft | `channel.crm` | `` CRM `` | `` CRM `` |
| draft | `channel.direct_mail` | `` Direct mail `` | `` Courrier publicitaire `` |
| draft | `channel.podcasts` | `` Podcasts `` | `` Podcasts `` |
| draft | `channel.retail_media` | `` Retail media `` | `` Retail media `` |
| draft | `channel.sponsorship` | `` Sponsorship `` | `` Sponsoring `` |
| draft | `channel.promotion` | `` Promotion `` | `` Promotion `` |

## Evidence grades and reasons

| | Key | English | Français |
|---|---|---|---|
| draft | `grade.A` | `` Confident ``<br>the word for grade A, the strongest evidence | `` Solide `` |
| draft | `grade.B` | `` Likely ``<br>the word for grade B | `` Probable `` |
| draft | `grade.C` | `` Unclear ``<br>the word for grade C | `` Incertain `` |
| draft | `grade.D` | `` Unreliable ``<br>the word for grade D, the weakest evidence | `` Non fiable `` |
| draft | `grade.none` | `` Not graded `` | `` Sans niveau `` |
| draft | `grade.graded` | `` graded {word} ({grade}) ``<br>after a channel's name, mid-sentence: graded Unclear (C) | `` de niveau {word} ({grade}) `` |
| draft | `grade.not_graded` | `` not graded ``<br>mid-sentence | `` sans niveau de preuve `` |
| draft | `grade.tag` | `` (graded {word}, {grade}) ``<br>in brackets right after a channel's name | `` (niveau {word}, {grade}) `` |
| draft | `grade.tag_none` | `` (not graded) `` | `` (sans niveau de preuve) `` |
| draft | `grade.one_model` | `` One model: agreement not checked ``<br>a label shown wherever grades are, when only one model stands behind them | `` Un seul modèle : accord non vérifié `` |
| draft | `grade.not_compared` | `` Models not compared: agreement not checked ``<br>the same label when several engines were fitted but none could be compared | `` Modèles non comparés : accord non vérifié `` |
| draft | `grade.unchecked_channel` | `` {channel}: agreement not checked ``<br>the same label when it is true of one channel only | `` {channel} : accord non vérifié `` |
| draft | `grade.unchecked_channels` | `` {n} channels: agreement not checked ``<br>the same label for two or more channels, but not all | `` {n} canaux : accord non vérifié `` |
| draft | `grade.one_engine` | `` One engine: agreement not checked ``<br>the same label when several models stand behind the grades but one engine fitted them all | `` Un seul moteur : accord non vérifié `` |
| draft | `grade.tagged_claim` | `` {claim} {tag}{stop} ``<br>a sentence, its grade in brackets, then its full stop | `` {claim} {tag}{stop} `` |
| draft | `grade.not_graded_note` | `` –: not graded. This report has no evidence grades for these channels yet. `` | `` – : sans niveau. Ce rapport n'a pas encore de niveau de preuve pour ces canaux. `` |
| draft | `grade.not_graded_finding_note_one` | `` –: not graded. These findings are about media as a whole or the tests, not one channel, so they carry no evidence grade. `` | `` – : sans niveau. Ces constats portent sur l'ensemble des médias ou sur les tests, et non sur un canal : ils n'ont donc pas de niveau de preuve. `` |
| draft | `grade.not_graded_finding_note` | `` –: not graded. These findings are about media as a whole, the regions or the tests, not one channel, so they carry no evidence grade. `` | `` – : sans niveau. Ces constats portent sur l'ensemble des médias, sur les régions ou sur les tests, et non sur un canal : ils n'ont donc pas de niveau de preuve. `` |
| draft | `why.high_weeks` | `` It runs in high-sales weeks, so part of its credit may belong to the season. ``<br>it: a media channel | `` Ce canal est actif pendant les semaines de fortes ventes : une partie de son effet pourrait donc revenir à la saison. `` |
| draft | `why.alongside` | `` It airs alongside other channels, so part of its credit is shared. ``<br>it: a media channel | `` Ce canal est diffusé en même temps que d'autres : une partie de son effet est donc partagée. `` |
| draft | `check.convergence` | `` Convergence ``<br>names of the checks on a fitted model | `` Convergence `` |
| draft | `check.convergence_undefined_r_hat` | `` Convergence (undefined R-hat) `` | `` Convergence (R-hat indéfini) `` |
| draft | `check.divergences` | `` Divergences `` | `` Divergences `` |
| draft | `check.effective_sample_size` | `` Effective sample size `` | `` Taille effective d'échantillon `` |
| draft | `check.engine_review` | `` Engine review `` | `` Examen du moteur `` |
| draft | `check.regions` | `` Regions `` | `` Régions `` |
| draft | `check.weeks_per_region` | `` Weeks per region `` | `` Semaines par région `` |
| draft | `check.weeks_in_the_data` | `` Weeks in the data `` | `` Semaines dans les données `` |
| draft | `check.data_check` | `` Data check `` | `` Contrôle des données `` |
| draft | `check.goodness_of_fit` | `` Goodness of fit `` | `` Qualité d'ajustement `` |
| draft | `check.baseline` | `` Baseline `` | `` Niveau de base `` |
| draft | `check.calibration` | `` Calibration `` | `` Calibration `` |
| draft | `check.curve_shape` | `` Curve shape `` | `` Forme des courbes `` |
| draft | `check.high_variance` | `` High variance `` | `` Variance élevée `` |
| draft | `check.model_selection_spread` | `` Model-selection spread `` | `` Écart entre modèles candidats `` |
| draft | `check.decomposition_decomp_rssd` | `` Decomposition (DECOMP.RSSD) `` | `` Décomposition (DECOMP.RSSD) `` |
| draft | `check.posterior_predictive_check` | `` Posterior predictive check `` | `` Contrôle prédictif a posteriori `` |
| draft | `check.prior_posterior_shift` | `` Prior-posterior shift `` | `` Écart entre a priori et a posteriori `` |
| draft | `check.potential_bias` | `` Potential bias `` | `` Biais potentiel `` |
| draft | `check.implausible_roi` | `` Implausible ROI `` | `` ROI non plausible `` |
| draft | `check.roi_consistency` | `` ROI consistency `` | `` Cohérence du ROI `` |

## The appendix slides

| | Key | English | Français |
|---|---|---|---|
| draft | `a14.banner` | `` ILLUSTRATIVE LAYOUT · values and grades are examples, not this business · real values need creative-level data `` | `` MISE EN PAGE ILLUSTRATIVE · valeurs et niveaux sont des exemples, pas cette entreprise · les vraies valeurs demandent des données par création `` |
| draft | `scen.cut` | `` Budget cut ``<br>the names of the three standard budget scenarios | `` Budget réduit `` |
| draft | `scen.flat` | `` Optimized flat ``<br>the same budget as today, better divided | `` Budget constant optimisé `` |
| draft | `scen.best` | `` Best case `` | `` Meilleur cas `` |
| draft | `scen.no_range` | `` no range `` | `` sans intervalle `` |
| draft | `scen.item_locked` | `` {name} locked at {amount} ``<br>a limit set by the business on a channel's spend | `` {name} : montant bloqué à {amount} `` |
| draft | `scen.item_bound` | `` {name} {side, select, min {at least} other {at most}} {amount} `` | `` {name} : {side, select, min {au moins} other {au plus}} {amount} `` |
| draft | `scen.item_vendor` | `` {vendor} minimum of {amount} on {name} `` | `` minimum {vendor} de {amount} sur {name} `` |
| draft | `scen.item_group` | `` {name} share {side, select, min {at least} other {at most}} {share} `` | `` part de {name} : {side, select, min {au moins} other {au plus}} {share} `` |
| draft | `scen.cant_floors` | `` Can't be planned: locked spend and minimums add to {floors}, {over} above this scenario's {total}. `` | `` Impossible à planifier : les dépenses bloquées et les minimums totalisent {floors}, soit {over} de plus que le total de ce scénario ({total}). `` |
| draft | `scen.cant_vendor` | `` Can't be planned: {name}'s vendor minimums add to {floor}, above its maximum of {ceiling}. `` | `` Impossible à planifier : les minimums fournisseurs de {name} totalisent {floor}, au-dessus de son maximum de {ceiling}. `` |
| draft | `scen.cant_alone` | `` Can't be planned: {item} can't be met within this scenario's budget and bands. `` | `` Impossible à planifier : cette contrainte ne tient pas dans le budget et les bornes de ce scénario : {item}. `` |
| draft | `scen.cant_together` | `` Can't be planned: {items} can't all be met within this scenario's budget and bands. `` | `` Impossible à planifier : ces contraintes ne tiennent pas toutes dans le budget et les bornes de ce scénario : {items}. `` |
| draft | `scen.sub` | `` {way, select, same {Same budget} less {{change} less budget} other {{change} more budget}}; each channel kept between {lo} and {hi} of today's spend ``<br>lo and hi: multiples, such as 0.7× | `` {way, select, same {Même budget} less {Budget réduit de {change}} other {Budget augmenté de {change}}} ; chaque canal maintenu entre {lo} et {hi} des dépenses actuelles `` |
| draft | `scen.flag_widened` | `` widened by a constraint ``<br>short flags beside a channel's change in spend | `` élargi par une contrainte `` |
| draft | `scen.flag_d` | `` D: test first `` | `` D : tester d'abord `` |
| draft | `scen.flag_ungraded` | `` not graded: test first `` | `` sans niveau : tester d'abord `` |
| draft | `scen.flag_missing` | `` not in every model ``<br>beside a channel's planned move | `` pas dans tous les modèles `` |
| draft | `scen.flag_d_no_test` | `` D: evidence first ``<br>in place of 'D: test first' when no test can be recommended yet | `` D : preuves d'abord `` |
| draft | `scen.flag_ungraded_no_test` | `` not graded: evidence first ``<br>in place of 'not graded: test first' when no test can be recommended yet | `` sans niveau : preuves d'abord `` |
| draft | `scen.flag_beyond` | `` beyond observed spend `` | `` au-delà des dépenses observées `` |
| draft | `scen.flag_pace` | `` {grade}: at most {limit} a quarter ``<br>beside a move larger than the channel's grade allows in one quarter; limit: 5% | `` {grade} : {limit} max. par trimestre `` |
| draft | `scen.budget` | `` Media budget {yearly, select, true {/ year} other {/ period}} `` | `` Budget média {yearly, select, true {/ an} other {/ période}} `` |
| draft | `scen.revenue` | `` Revenue change {yearly, select, true {/ year} other {/ period}} `` | `` Variation du CA {yearly, select, true {/ an} other {/ période}} `` |
| draft | `scen.profit` | `` Profit change {margin} `` | `` Var. du profit {margin} `` |
| draft | `scen.ci` | `` 90%: {range} ``<br>the 90% range of the figure above it | `` 90 % : {range} `` |
| draft | `scen.locked` | `` Locked: `` | `` Bloqué : `` |
| draft | `scen.locked_text` | `` total {change}; unlocked {unlocked} because {amount} is contracted ``<br>change: the whole budget's; unlocked: the change left for the channels that can move | `` total {change} ; non bloqué {unlocked}, car {amount} sont sous contrat `` |
| draft | `scen.constraints` | `` Constraints: `` | `` Contraintes : `` |
| draft | `scen.cost_single` | `` {subject, select, true {the constraints } other {}}change revenue by {amount}, a single estimate ``<br>without its subject it follows Constraints and a colon | `` {subject, select, true {les contraintes modifient le chiffre d'affaires} other {effet sur le chiffre d'affaires}} de {amount}, estimation unique `` |
| draft | `scen.cost_none` | `` {subject, select, true {the constraints } other {}}have no measurable cost: they change revenue by {range} (90% range) `` | `` {subject, select, true {les contraintes n'ont pas} other {pas}} de coût mesurable : effet sur le chiffre d'affaires de {range} (intervalle à 90 %) `` |
| draft | `scen.cost_adds` | `` {subject, select, true {the constraints } other {}}widen the bands and add {amount} revenue ({range}) `` | `` {subject, select, true {les contraintes élargissent les bornes et ajoutent} other {bornes élargies, soit}} {amount} de chiffre d'affaires{subject, select, true {} other { en plus}} ({range}) `` |
| draft | `scen.cost` | `` {subject, select, true {the constraints } other {}}cost {amount} revenue ({range}) `` | `` {subject, select, true {les contraintes coûtent} other {coût de}} {amount} de chiffre d'affaires ({range}) `` |
| draft | `scen.robyn` | `` Robyn's part of each range is the spread across its candidate models, not a measure of uncertainty, so the ranges show how much those models differ too. `` | `` La part de Robyn dans chaque intervalle est l'écart entre ses modèles candidats, et non une mesure d'incertitude : les intervalles montrent donc aussi à quel point ces modèles diffèrent. `` |
| draft | `scen.point_only` | `` {names} {n, plural, one {gives} other {give}} a single estimate, so {n, plural, one {it counts} other {they count}} in the middle values but not in the 90% ranges. `` | `` {names} {n, plural, one {donne} other {donnent}} une estimation unique : elle compte dans les valeurs médianes, mais pas dans les intervalles à 90 %. `` |
| draft | `scen.moves` | `` Biggest moves `` | `` Principaux mouvements `` |
| draft | `scen.kicker_one` | `` BUDGET SCENARIOS `` | `` SCÉNARIOS DE BUDGET `` |
| draft | `scen.kicker` | `` BUDGET SCENARIOS · {name} ``<br>name: all regions, or one region, in capitals | `` SCÉNARIOS DE BUDGET · {name} `` |
| draft | `scen.all_regions` | `` ALL REGIONS `` | `` TOUTES LES RÉGIONS `` |
| draft | `scen.lead` | `` {margin, cap} {sure, select, yes {every scenario raises profit} likely {every scenario probably raises profit} other {not every scenario raises profit}} ``<br>margin: at a 40% margin | `` {margin, cap}, {sure, select, yes {tous les scénarios augmentent le profit} likely {tous les scénarios augmentent probablement le profit} other {le profit n'augmente pas dans tous les scénarios}} `` |
| draft | `scen.lead_out` | `` {out, spell, cap} of {n, spell} scenarios can't be planned under the business constraints; {margin} {sure, select, yes {each raises profit} likely {each probably raises profit} other {not every plan raises profit}} `` | `` Avec les contraintes de l'entreprise, {out, spell} {out, plural, one {scénario} other {scénarios}} sur {n, spell} {out, plural, one {est impossible} other {sont impossibles}} à planifier ; {margin}, {sure, select, yes {chacun des autres augmente le profit} likely {chacun des autres augmente probablement le profit} other {le profit n'augmente pas dans tous les autres}} `` |
| draft | `scen.lead_only` | `` {out, spell, cap} of {n, spell} scenarios can't be planned under the business constraints; {margin}, {name}, the one that can, {sure, select, yes {raises} likely {probably raises} other {doesn't clearly raise}} profit ({money} {yearly, select, true {a year} other {over the period}}) `` | `` Avec les contraintes de l'entreprise, {out, spell} {out, plural, one {scénario} other {scénarios}} sur {n, spell} {out, plural, one {est impossible} other {sont impossibles}} à planifier ; {margin}, le seul possible, « {name} », {sure, select, yes {augmente le profit} likely {augmente probablement le profit} other {n'augmente pas clairement le profit}} ({money} {yearly, select, true {par an} other {sur la période}}) `` |
| draft | `scen.most` | `` {lead}; {name} makes the most ({money} {yearly, select, true {a year} other {over the period}}) `` | `` {lead} ; « {name} » rapporte le plus ({money} {yearly, select, true {par an} other {sur la période}}) `` |
| draft | `scen.headline` | `` {text}{but, select, weak {, but most of its moves are on {names}} ungraded {, but the channels aren't graded yet, so test before moving money} other {}}. ``<br>its: the most profitable scenario's | `` {text}{but, select, weak {, mais l'essentiel de ses mouvements porte sur {names}} ungraded {, mais les canaux n'ont pas encore de niveau de preuve : testez avant de déplacer de l'argent} other {}}. `` |
| draft | `scen.tagged` | `` {name} {tag} ``<br>a channel and its grade in brackets | `` {name} {tag} `` |
| draft | `scen.count_d` | `` {n, spell} {n, plural, one {channel} other {channels}} {graded} `` | `` {n, spell} {n, plural, one {canal} other {canaux}} {graded} `` |
| draft | `scen.count_ungraded` | `` {n, spell} not graded `` | `` {n, spell} sans niveau de preuve `` |
| draft | `scen.none` | `` No scenario can be planned under the business constraints as set; each names the conflict. `` | `` Aucun scénario n'est possible avec les contraintes fixées par l'entreprise ; chacun indique le conflit. `` |
| draft | `scen.note` | `` {yearly, select, true {Per year.} other {Over the period (an export gives no period length).}} {n, plural, =1 {Plans are checked against the model's 90% range{robyn, select, true { (for Robyn, the range shows how much its candidate models differ, not statistical uncertainty)} other {}}.} other {Plans are built on the average curve across {n, spell} models and checked against each model's 90% range{robyn, select, true { (for Robyn, the range shows how much its candidate models differ, not statistical uncertainty)} other {}}.{graded, select, true {{shows_d, select, true { Moves graded D are flagged: {no_test, select, true {evidence first} other {test first}}.} other {}}} other { The channels aren't graded, so every move is flagged: test first.}}}} `` | `` {yearly, select, true {Par an.} other {Sur la période (un export n'indique pas sa durée).}} {n, plural, =1 {Les plans sont vérifiés par rapport à l'intervalle à 90 % du modèle{robyn, select, true { (pour Robyn, l'intervalle montre l'écart entre ses modèles candidats, et non l'incertitude statistique)} other {}}.} other {Les plans reposent sur la courbe moyenne de {n, spell} modèles et sont vérifiés par rapport à l'intervalle à 90 % de chacun{robyn, select, true { (pour Robyn, l'intervalle montre l'écart entre ses modèles candidats, et non l'incertitude statistique)} other {}}.{graded, select, true {{shows_d, select, true { Les mouvements de niveau D sont signalés : {no_test, select, true {preuves d'abord} other {tester d'abord}}.} other {}}} other { Les canaux n'ont pas de niveau de preuve : chaque mouvement est donc signalé, tester d'abord.}}}} `` |
| draft | `scen.note_pace` | `` A quarterly limit marks a move too large for one quarter. {yearly, select, true {Yearly figures} other {The figures}} apply once every move is complete, which can take several years. `` | `` Une limite trimestrielle signale un mouvement trop grand pour un trimestre. Les montants {yearly, select, true {annuels } other {}}s'appliquent une fois tous les mouvements terminés, ce qui peut prendre plusieurs années. `` |
| draft | `scen.note_table` | `` Regions: each region optimised on its own {model} curves. `` | `` Régions : chacune est optimisée sur ses propres courbes {model}. `` |
| draft | `scen.more_pages` | `` {some, select, true {The other {n, spell} {n, plural, one {region} other {regions}}} other {{all, cap}}} {n, plural, one {is} other {are}} in the appendix, on a page of {n, plural, one {its} other {their}} own or in the regional summary. ``<br>all: both regions, all three regions | `` {some, select, true {{n, plural, one {L'autre région est} other {Les {n, spell} autres régions sont}}} other {{all, cap} {n, plural, one {est} other {sont}}}} en annexe, sur {n, plural, one {sa propre page} other {leur propre page}} ou dans la synthèse régionale. `` |
| draft | `scen.more_hidden` | `` {n, spell, cap} more {n, plural, one {region} other {regions}} not shown: the region pages need the weekly data, which this report wasn't given. `` | `` {n, plural, one {Une autre région n'est pas affichée} other {{n, spell, cap} autres régions ne sont pas affichées}} : les pages régionales demandent les données hebdomadaires, qui n'ont pas été fournies à ce rapport. `` |
| draft | `scen.note_constraints` | `` Plans follow the business constraints set for this report; A7 shows the unconstrained optimum beside each. `` | `` Les plans respectent les contraintes de l'entreprise fixées pour ce rapport ; la page A7 montre à côté l'optimum sans contrainte. `` |
| draft | `scen.col_budget` | `` Budget {yearly, select, true {/ year} other {/ period}} `` | `` Budget {yearly, select, true {/ an} other {/ période}} `` |
| draft | `scen.col_revenue` | `` {name}: revenue {yearly, select, true {/ year} other {/ period}} ``<br>name: a scenario's | `` {name} : CA {yearly, select, true {/ an} other {/ période}} `` |
| draft | `a1.kicker` | `` A1 · REVENUE BREAKDOWN `` | `` A1 · DÉCOMPOSITION DU CHIFFRE D'AFFAIRES `` |
| draft | `a1.media` | `` Media {share} `` | `` Médias {share} `` |
| draft | `a1.base` | `` Base {share} ``<br>base: revenue that isn't credited to paid media | `` Base {share} `` |
| draft | `a1.headline` | `` Most revenue would happen without media; {n, plural, =1 {the model puts} other {the models put}} media's share at {span}. `` | `` L'essentiel du chiffre d'affaires existerait sans les médias ; {n, plural, =1 {le modèle estime} other {les modèles estiment}} leur part à {span}. `` |
| draft | `a1.headline_large` | `` Media drives a large share of revenue: {n, plural, =1 {the model puts} other {the models put}} it at {span}. `` | `` Les médias génèrent une grande part du chiffre d'affaires : {n, plural, =1 {le modèle l'estime} other {les modèles l'estiment}} à {span}. `` |
| draft | `a1.note` | `` Base = revenue the models attribute to everything except paid media: seasonality, price, promotion, availability, distribution, trend and brand. Shares use each model's total over the full period. `` | `` Base = chiffre d'affaires que les modèles attribuent à tout sauf aux médias payants : saisonnalité, prix, promotion, disponibilité, distribution, tendance et marque. Les parts utilisent le total de chaque modèle sur toute la période. `` |
| draft | `a1.region_sub` | `` {amount} revenue `` | `` {amount} de CA `` |
| draft | `a1.other_regions` | `` {n} other regions ``<br>the last card, for the smallest regions together, when a business has more regions than the slide has cards for | `` {n} autres régions `` |
| draft | `a1.regions` | `` Media share of revenue by region ({model}) `` | `` Part des médias dans le chiffre d'affaires par région ({model}) `` |
| draft | `a2.kicker` | `` A2 · SEASONALITY `` | `` A2 · SAISONNALITÉ `` |
| draft | `a2.same` | `` Revenue follows the same yearly shape each year, peaking in week {week}; the models remove this pattern before crediting media. `` | `` Le chiffre d'affaires suit chaque année le même profil, avec un pic en semaine {week} ; les modèles retirent ce profil avant de créditer les médias. `` |
| draft | `a2.differs` | `` Revenue's yearly shape changes from year to year (peak in week {week} on average), so the seasonal pattern is harder for the models to separate from media. `` | `` Le profil annuel du chiffre d'affaires change d'une année à l'autre (pic en semaine {week} en moyenne) : les modèles séparent donc plus difficilement la saisonnalité de l'effet des médias. `` |
| draft | `a2.footnote_one` | `` Weekly revenue by year (correlation between years' shapes {value} at the lowest). `` | `` Chiffre d'affaires hebdomadaire par année (corrélation la plus basse entre les profils annuels : {value}). `` |
| draft | `a2.footnote` | `` Weekly revenue, all regions, by year (correlation between years' shapes {value} at the lowest). `` | `` Chiffre d'affaires hebdomadaire, toutes régions, par année (corrélation la plus basse entre les profils annuels : {value}). `` |
| draft | `a3.kicker` | `` A3 · MEDIA CALENDAR `` | `` A3 · CALENDRIER MÉDIA `` |
| draft | `a3.mixed` | `` {always} {n, plural, one {is} other {are}} always on; {flighted} {m, plural, one {runs} other {run}} in flights. ``<br>names of channels; n and m count them; in flights: in bursts of weeks | `` Diffusion continue : {always} ; diffusion par vagues : {flighted}. `` |
| draft | `a3.always` | `` Every channel is always on, so the models separate them only by how spend varies week to week. `` | `` Tous les canaux sont diffusés en continu : les modèles ne les distinguent que par les variations hebdomadaires de leurs dépenses. `` |
| draft | `a3.flights` | `` Every channel runs in flights; weeks off air give the models clean comparisons. `` | `` Tous les canaux sont diffusés par vagues ; les semaines sans diffusion donnent aux modèles des comparaisons nettes. `` |
| draft | `a3.footnote` | `` Each cell is one week; darker means more spend relative to that channel's own peak week. National totals. `` | `` Chaque case est une semaine ; plus elle est foncée, plus les dépenses sont proches de la semaine la plus forte de ce canal. Totaux nationaux. `` |
| draft | `a4.kicker` | `` A4 · REGIONS COMPARED `` | `` A4 · COMPARAISON DES RÉGIONS `` |
| draft | `a4.headline` | `` {best} gets the most from each {spent_in, select, dollars {media dollar} none {unit of media spend} other {{one} of media}} ({best_value}); {worst} the least ({worst_value}). `` | `` Pour {spent_in, select, none {1 unité dépensée en médias} other {{one} de médias}}, {best} obtient le plus ({best_value}) et {worst} le moins ({worst_value}). `` |
| draft | `a4.growth` | `` Growth `` | `` Croissance `` |
| draft | `a4.growth_years` | `` Growth {from}–{to} `` | `` Évol. {from}–{to} `` |
| draft | `a4.share` | `` Share `` | `` Part `` |
| draft | `a4.spend` | `` Media spend `` | `` Dépenses média `` |
| draft | `a4.spend_share` | `` Share of spend `` | `` Part des dépenses `` |
| draft | `a4.footnote` | `` Growth compares the first and last whole years. `` | `` La croissance compare la première et la dernière année complète. `` |
| draft | `a5.kicker` | `` A5 · REGIONS `` | `` A5 · RÉGIONS `` |
| draft | `a5.headline` | `` {fastest} grew fastest; {largest} remains the largest region by revenue. `` | `` {fastest} a la croissance la plus rapide ; {largest} reste la première région en chiffre d'affaires. `` |
| draft | `a5.headline_same` | `` {largest} is both the largest region and the fastest growing. `` | `` {largest} est à la fois la première région et celle qui croît le plus vite. `` |
| draft | `a5.footnote` | `` Revenue by year from the weekly data. `` | `` Chiffre d'affaires par année, d'après les données hebdomadaires. `` |
| draft | `a5.change` | `` Change, year on year `` | `` Variation d'une année à l'autre `` |
| draft | `a6.kicker` | `` A6 · RETURN BY REGION `` | `` A6 · RENDEMENT PAR RÉGION `` |
| draft | `a6.trail` | `` {names} {n, plural, one {returns} other {return}} less than {one_back} per {one} in every region `` | `` {names} {n, plural, one {rapporte} other {rapportent}} moins de {one_back} pour {one} dans toutes les régions `` |
| draft | `a6.none` | `` No channel clears profit breakeven in every region. `` | `` Aucun canal ne dépasse le seuil de rentabilité dans toutes les régions. `` |
| draft | `a6.above` | `` above profit breakeven ({be}) `` | `` au-dessus du seuil de rentabilité ({be}) `` |
| draft | `a6.between` | `` between {lo} and {be} `` | `` entre {lo} et {be} `` |
| draft | `a6.below` | `` below {lo} `` | `` sous {lo} `` |
| draft | `a6.legend` | `` Revenue per {one}, {model} model `` | `` Chiffre d'affaires pour {one}, modèle {model} `` |
| draft | `region.kicker` | `` REGION · {name} ``<br>the region's name in capitals | `` RÉGION · {name} `` |
| draft | `region.leads` | `` {name} leads `` | `` {name} en tête `` |
| draft | `region.leads_likely` | `` {name} probably leads `` | `` {name} probablement en tête `` |
| draft | `region.headline` | `` {name}: media drives {share} of revenue at {roi} per {one}; {lead} and {low} trails. `` | `` {name} : les médias génèrent {share} du chiffre d'affaires, à {roi} pour {one} ; {lead}, {low} en queue. `` |
| draft | `region.test` | `` {test} from {date}: {lift} ({used, select, true {used} other {set aside}}) ``<br>test: TV go dark | `` {test}, à partir du {date} : {lift} ({used, select, true {utilisé} other {écarté}}) `` |
| draft | `region.no_estimate` | `` no estimate `` | `` pas d'estimation `` |
| draft | `region.breakeven` | `` profit breakeven `` | `` seuil de rentabilité `` |
| draft | `region.headline_one` | `` {name}: media drives {share} of revenue at {roi} per {one}. ``<br>when only one channel is in every model | `` {name} : les médias génèrent {share} du chiffre d'affaires, à {roi} pour {one}. `` |
| draft | `region.strongest` | `` STRONGEST HERE `` | `` LES PLUS FORTS ICI `` |
| draft | `region.strongest_text` | `` {a} and {b} return most. `` | `` {a} et {b} rapportent le plus. `` |
| draft | `region.weakest` | `` WEAKEST HERE `` | `` LES PLUS FAIBLES ICI `` |
| draft | `region.weakest_text` | `` {a} and {b} return least. `` | `` {a} et {b} rapportent le moins. `` |
| draft | `region.versus` | `` VERSUS NATIONAL `` | `` PAR RAPPORT AU NATIONAL `` |
| draft | `region.implication` | `` IMPLICATION `` | `` CONSÉQUENCE `` |
| draft | `region.implication_text` | `` Regional effects are partially pooled toward the national ones: test a regional split before planning it. `` | `` Les effets régionaux sont en partie rapprochés des effets nationaux : testez une répartition régionale avant de la planifier. `` |
| draft | `region.same` | `` {name}'s return matches its national one `` | `` {name} : rendement égal au niveau national `` |
| draft | `region.differs` | `` {name}'s return is {size} {above, select, true {above} other {below}} its national one `` | `` {name} : rendement {above, select, true {supérieur} other {inférieur}} de {size} au niveau national `` |
| draft | `region.kpi_revenue` | `` Revenue, whole period `` | `` Chiffre d'affaires, toute la période `` |
| draft | `region.of_total` | `` {share} of total `` | `` {share} du total `` |
| draft | `region.weekly` | `` Weekly revenue `` | `` Chiffre d'affaires hebdomadaire `` |
| draft | `region.bars` | `` Revenue per {one} by channel in {name} (bar) and nationally (tick) `` | `` Chiffre d'affaires pour {one} par canal, {name} (barre) et national (repère) `` |
| draft | `region.tests` | `` Tests in this region `` | `` Tests dans cette région `` |
| draft | `region.scenario` | `` {name}: rebalancing the same {amount} {yearly, select, true {a year} other {over the period}} {adds, select, true {adds} other {loses}} {change} revenue; the most profitable option here is {best}. ``<br>best: a scenario's name | `` {name} : rééquilibrer les mêmes {amount} {yearly, select, true {par an} other {sur la période}} {adds, select, true {ajoute} other {fait perdre}} {change} de chiffre d'affaires ; l'option la plus rentable ici est « {best} ». `` |
| draft | `region.changes` | `` Spend change by channel, each scenario `` | `` Variation des dépenses par canal, pour chaque scénario `` |
| draft | `region.scenario_note` | `` Per year, on {model}'s curves for {name}; business constraints apply to the national plan only. Profit {margin}. `` | `` Par an, sur les courbes de {model} pour {name} ; les contraintes de l'entreprise ne s'appliquent qu'au plan national. Profit calculé {margin}. `` |
| draft | `rest.kicker` | `` REGIONS · THE REST `` | `` RÉGIONS · LES AUTRES `` |
| draft | `rest.kicker_all` | `` REGIONS · SUMMARY `` | `` RÉGIONS · SYNTHÈSE `` |
| draft | `rest.page` | `` {kicker} · {i} OF {n} `` | `` {kicker} · {i} SUR {n} `` |
| draft | `rest.lead` | `` The other {n, spell} {n, plural, one {region holds} other {regions hold}} {share} of revenue `` | `` {n, plural, one {L'autre région représente} other {Les {n, spell} autres régions représentent}} {share} du chiffre d'affaires `` |
| draft | `rest.lead_all` | `` {all, cap}, {share} of revenue ``<br>all: both regions, all three regions | `` {all, cap}, {share} du chiffre d'affaires `` |
| draft | `rest.headline` | `` {lead}; {best} gets the most from each {spent_in, select, dollars {media dollar} none {unit of media spend} other {{one} of media}} ({best_value}) and {worst} the least ({worst_value}). `` | `` {lead} ; pour {spent_in, select, none {1 unité dépensée en médias} other {{one} de médias}}, {best} obtient le plus ({best_value}) et {worst} le moins ({worst_value}). `` |
| draft | `rest.headline_one` | `` {lead}; it gets {value} from each {spent_in, select, dollars {media dollar} none {unit of media spend} other {{one} of media}}. `` | `` {lead} ; elle obtient {value} pour {spent_in, select, none {1 unité dépensée en médias} other {{one} de médias}}. `` |
| draft | `rest.why` | `` The {n, spell} largest regions by revenue have their own pages; the rest are summarised here, largest first. `` | `` Les {n, spell} premières régions en chiffre d'affaires ont leur propre page ; les autres sont résumées ici, de la plus grande à la plus petite. `` |
| draft | `rest.why_all` | `` No region has a page of its own in this report, so every region is summarised here, largest first. `` | `` Aucune région n'a sa propre page dans ce rapport : toutes sont résumées ici, de la plus grande à la plus petite. `` |
| draft | `rest.columns` | `` Scenario columns: revenue change {yearly, select, true {a year} other {over the period}}, median (90% range), on {model}'s curves for each region with the presets' bands; business constraints apply to the national plan only. `` | `` Colonnes des scénarios : variation du chiffre d'affaires {yearly, select, true {par an} other {sur la période}}, médiane (intervalle à 90 %), sur les courbes de {model} pour chaque région, avec les bornes des scénarios ; les contraintes de l'entreprise ne s'appliquent qu'au plan national. `` |
| draft | `a7.kicker_one` | `` A7 · SCENARIOS · BY CHANNEL `` | `` A7 · SCÉNARIOS · PAR CANAL `` |
| draft | `a7.kicker` | `` A7 · SCENARIOS · ALL REGIONS, BY CHANNEL `` | `` A7 · SCÉNARIOS · TOUTES RÉGIONS, PAR CANAL `` |
| draft | `a7.today` | `` Today {yearly, select, true {/ year} other {/ period}} `` | `` Aujourd'hui {yearly, select, true {/ an} other {/ période}} `` |
| draft | `a7.free` | `` {name} · free ``<br>a scenario planned without the business's own limits | `` {name} · libre `` |
| draft | `a7.constrained` | `` · constrained ``<br>the same scenario with them; under the heading before it | `` · contraint `` |
| draft | `a7.next` | `` Next {one} returns `` | `` {one_more} de plus rapporte `` |
| draft | `a7.widens` | `` widens ``<br>a small tag: a constraint takes this channel outside the scenario's band | `` élargit `` |
| draft | `a7.within` | `` The flat plan keeps every channel within 5% of today's spend. `` | `` Le plan à budget constant garde chaque canal à moins de 5 % des dépenses actuelles. `` |
| draft | `a7.channels` | `` {n, spell} channels `` | `` {n, spell} canaux `` |
| draft | `a7.no_channel` | `` no channel `` | `` aucun canal `` |
| draft | `a7.headline` | `` The flat plan moves money from {from}{never, select, true {, which no scenario raises,} other {}} to {to}{ungraded, plural, =0 {} one {; {ungraded_names} isn't graded yet: {no_test, select, true {evidence first} other {test before moving}}} other {; {ungraded_names} aren't graded yet: {no_test, select, true {evidence first} other {test before moving}}}}{weak, select, none {} one {; {weak_name} is {graded}: {no_test, select, true {evidence first} other {test before moving it}}} all {; all of them are {graded}: {no_test, select, true {evidence first} other {test before moving}}} other {; {n, spell} of the {total, spell} are {graded}: {no_test, select, true {evidence first} other {test before moving}}}}. ``<br>no_test: the report recommends no test yet | `` Le plan à budget constant prend de l'argent à {from}{never, select, true {, que nul scénario n'augmente,} other {}} pour le donner à {to}{ungraded, plural, =0 {} one { ; {ungraded_names} est encore sans niveau de preuve : {no_test, select, true {preuves d'abord} other {tester avant de déplacer}}} other { ; {ungraded_names} sont encore sans niveau de preuve : {no_test, select, true {preuves d'abord} other {tester avant de déplacer}}}}{weak, select, none {} one { ; {weak_name} est {graded} : {no_test, select, true {preuves d'abord} other {tester avant de déplacer}}} all { ; tous sont {graded} : {no_test, select, true {preuves d'abord} other {tester avant de déplacer}}} other { ; {n, spell} sur {total, spell} {n, plural, one {est} other {sont}} {graded} : {no_test, select, true {preuves d'abord} other {tester avant de déplacer}}}}. `` |
| draft | `a7.binds` | `` {item} binds (others still conflict) ``<br>a constraint that limits the plan; the other constraints can't all be met | `` Limite active : {item} (d'autres restent en conflit) `` |
| draft | `a7.binds_widens` | `` {item} widens the band (adds {amount}) `` | `` Élargit les bornes : {item} (ajoute {amount}) `` |
| draft | `a7.binds_costs` | `` {item} costs {amount} ({range}) `` | `` {item} : coûte {amount} ({range}) `` |
| draft | `a7.binds_free` | `` {item} binds, no measurable cost `` | `` Limite active : {item}, sans coût mesurable `` |
| draft | `a7.note_constraints` | `` Free = the preset's bands only; constrained = with the business constraints. Single constraints' costs come from relaxing each alone and don't add up to the total. `` | `` Libre = seulement les bornes du scénario ; contraint = avec les contraintes de l'entreprise. Le coût de chaque contrainte s'obtient en la relâchant seule ; ces coûts ne s'additionnent pas. `` |
| draft | `a7.note` | `` Each scenario keeps every channel within its band so no plan strays far from spend the data has seen. `` | `` Chaque scénario garde chaque canal dans ses bornes, pour qu'aucun plan ne s'éloigne trop des dépenses observées dans les données. `` |
| draft | `a7.note_costs` | `` Costs are revenue {yearly, select, true {a year} other {over the period}}, checked against each model's 90% range; profit {margin} is the margin times the revenue figure (spend is the same in both plans). `` | `` Les coûts sont en chiffre d'affaires {yearly, select, true {par an} other {sur la période}}, vérifiés par rapport à l'intervalle à 90 % de chaque modèle ; le profit {margin} est la marge multipliée par le chiffre d'affaires (les dépenses sont les mêmes dans les deux plans). `` |
| draft | `a7b.kicker` | `` A7b · DO THE ENGINES AGREE ON THE ALLOCATION? `` | `` A7b · LES MOTEURS S'ACCORDENT-ILS SUR LA RÉPARTITION ? `` |
| draft | `a7b.verdict` | `` Verdict `` | `` Verdict `` |
| draft | `a7b.rank` | `` Rank of money added `` | `` Rang de l'argent ajouté `` |
| draft | `a7b.is_agree` | `` agree ``<br>the models' plans for one channel | `` d'accord `` |
| draft | `a7b.is_same_direction` | `` same direction `` | `` même sens `` |
| draft | `a7b.is_disagree` | `` disagree `` | `` en désaccord `` |
| draft | `a7b.up` | `` up ``<br>a model's plan would spend more on this channel | `` hausse `` |
| draft | `a7b.down` | `` down `` | `` baisse `` |
| draft | `a7b.hold` | `` hold `` | `` maintien `` |
| draft | `a7b.agree_way` | `` agree on which way to move {n, spell} {n, plural, one {channel's} other {channels'}} budget{amounts, select, some {, {differ, spell} of them by different amounts} all {, but by different amounts} other {}}{disagree, plural, =0 {} other {{amounts, select, same {} other {,}} and disagree on {disagree, spell}}} ``<br>follows The engines; which way: up, down or hold, never the size of a return | `` s'accordent sur le sens d'évolution du budget {n, plural, one {d'un canal} other {de {n, spell} canaux}}{amounts, select, some {, dont {differ, spell} avec des montants différents} all {, mais avec des montants différents} other {}}{disagree, plural, =0 {} other {{amounts, select, same {} other {,}} et divergent sur {disagree, spell}}} `` |
| draft | `a7b.disagree_way` | `` disagree on which way to move {n, spell} {n, plural, one {channel's} other {channels'}} budget ``<br>follows The engines | `` divergent sur le sens d'évolution du budget {n, plural, one {d'un canal} other {de {n, spell} canaux}} `` |
| draft | `a7b.headline` | `` The engines {parts}{split, select, true {; the largest split is {name}{tag}, where {a} would {a_adds, select, true {add} other {cut}} {a_amount} and {b} {b_adds, select, true {add} other {cut}} {b_amount}} other {}}. ``<br>tag: a grade in brackets with its space, or nothing | `` Les moteurs {parts}{split, select, true { ; le plus grand écart concerne {name}{tag} : {a} {a_adds, select, true {ajouterait} other {retirerait}} {a_amount} et {b} {b_adds, select, true {ajouterait} other {retirerait}} {b_amount}} other {}}. `` |
| draft | `a7b.scored` | `` Each plan scored under every engine `` | `` Chaque plan évalué par chaque moteur `` |
| draft | `a7b.scored_text` | `` Revenue change {yearly, select, true {a year} other {over the period}}, median (90% range). Each row is one engine's own optimum; columns score it. `` | `` Variation du chiffre d'affaires {yearly, select, true {par an} other {sur la période}}, médiane (intervalle à 90 %). Chaque ligne est l'optimum d'un moteur ; les colonnes l'évaluent. `` |
| draft | `a7b.score` | `` {model} {amount} ({range}) `` | `` {model} {amount} ({range}) `` |
| draft | `a7b.loses` | `` Loses under {models}. `` | `` Perd selon {models}. `` |
| draft | `a7b.plan` | `` {model}'s plan `` | `` Plan de {model} `` |
| draft | `a7b.note` | `` Each engine's own optimum under "{name}"{constraints, select, true { and the business constraints} other {}}. Direction: up, down, or hold (within ±5% of today's spend). Agree: same direction and sizes within a factor of {factor}; same direction: only the direction matches. Rank: where each engine puts the channel in its order of money added (1 = most). `` | `` Optimum de chaque moteur pour « {name} »{constraints, select, true { avec les contraintes de l'entreprise} other {}}. Sens : hausse, baisse ou maintien (à ±5 % des dépenses actuelles). D'accord : même sens et montants dans un rapport de {factor} au plus ; même sens : seul le sens concorde. Rang : place du canal dans l'ordre de l'argent ajouté par chaque moteur (1 = le plus). `` |
| draft | `a7b.no_plan` | `` No plan for {models}: the constraints can't all be met on its curves. `` | `` Pas de plan pour {models} : les contraintes ne peuvent pas toutes être respectées sur ses courbes. `` |
| draft | `a8.kicker` | `` A8 · REVENUE DRIVEN BY CHANNEL `` | `` A8 · CHIFFRE D'AFFAIRES GÉNÉRÉ PAR CANAL `` |
| draft | `a8.top` | `` {name} drove the most revenue of any channel `` | `` {name} est le canal qui a généré le plus de chiffre d'affaires `` |
| draft | `a8.top_likely` | `` {name} probably drove the most revenue of any channel `` | `` {name} est probablement le canal qui a généré le plus de chiffre d'affaires `` |
| draft | `a8.top_common` | `` {n, plural, =1 {{name, cap} is the only channel every model includes} other {Of the {n, spell} channels every model includes, {name} drove the most revenue}} `` | `` {n, plural, =1 {{name, cap} est le seul canal que tous les modèles incluent} other {Parmi les {n, spell} canaux que tous les modèles incluent, {name} est celui qui a généré le plus de chiffre d'affaires}} `` |
| draft | `a8.top_common_likely` | `` {n, plural, =1 {{name, cap} is the only channel every model includes} other {Of the {n, spell} channels every model includes, {name} probably drove the most revenue}} `` | `` {n, plural, =1 {{name, cap} est le seul canal que tous les modèles incluent} other {Parmi les {n, spell} canaux que tous les modèles incluent, {name} est probablement celui qui a généré le plus de chiffre d'affaires}} `` |
| draft | `a8.headline` | `` {claim}; {name}, your largest budget, drove {amount} against {top}. `` | `` {claim} ; {name}, votre plus gros budget, a généré {amount} contre {top}. `` |
| draft | `a8.headline_same` | `` {claim}, and it is also your largest budget. `` | `` {claim}, et c'est aussi votre plus gros budget. `` |
| draft | `a8.bars` | `` Bar: middle of the models. Whiskers: lowest to highest model. `` | `` Barre : milieu des modèles. Traits : du modèle le plus bas au plus haut. `` |
| draft | `a8.period` | `` Revenue over the full {weeks, plural, =0 {period} other {{weeks} weeks}}. `` | `` Chiffre d'affaires sur {weeks, plural, =0 {toute la période} other {l'ensemble des {weeks} semaines}}. `` |
| draft | `a9.kicker` | `` A9 · FUNNEL VIEW `` | `` A9 · VUE PAR ÉTAPE DU FUNNEL `` |
| draft | `a9.stage` | `` {stage, select, Upper {Upper funnel} Mid {Mid funnel} Lower {Lower funnel} other {{stage} funnel}} ``<br>stages of the marketing funnel | `` {stage, select, Upper {Haut de funnel} Mid {Milieu de funnel} Lower {Bas de funnel} other {Funnel {stage}}} `` |
| draft | `a9.stage_name` | `` {stage, select, Upper {Upper} Mid {Mid} Lower {Lower} other {{stage}}} ``<br>the same without the word funnel, in a list that starts with it | `` {stage, select, Upper {Haut} Mid {Milieu} Lower {Bas} other {{stage}}} `` |
| draft | `a9.per_unit` | `` revenue per {one} `` | `` de chiffre d'affaires pour {one} `` |
| draft | `a9.spend` | `` {amount} · {share} of spend `` | `` {amount} · {share} des dépenses `` |
| draft | `a9.cpm` | `` CPM {value} ``<br>cost per 1,000 impressions | `` CPM {value} `` |
| draft | `a9.alike` | `` Returns are similar at every funnel stage ({range} per {one}): each stage mixes strong and weak channels, so channel choice matters more than funnel split. `` | `` Les rendements sont similaires à chaque étape du funnel ({range} pour {one}) : chaque étape mêle canaux forts et faibles, le choix des canaux compte donc plus que la répartition par étape. `` |
| draft | `a9.differ` | `` Returns differ by funnel stage ({range} per {one}), but each stage mixes channels, so the split follows the channels in it. `` | `` Les rendements diffèrent selon l'étape du funnel ({range} pour {one}), mais chaque étape mêle plusieurs canaux : la répartition suit donc les canaux qui la composent. `` |
| draft | `a9.footnote` | `` Each funnel stage's return is the spend-weighted return of the channels in it (middle model), using the funnel tags in the media detail file. Funnel returns are not estimated separately by the models. `` | `` Le rendement de chaque étape est la moyenne de ses canaux pondérée par les dépenses (modèle médian), selon les étiquettes de funnel du fichier de détail média. Les modèles n'estiment pas séparément les rendements par étape. `` |
| draft | `dive.varies` | `` Its spend varies on its own, so the models can separate it. `` | `` Ses dépenses varient indépendamment : les modèles peuvent isoler son effet. `` |
| draft | `dive.little_variation` | `` Its spend didn't change enough on its own for the models to separate it well. `` | `` Ses dépenses n'ont pas assez varié indépendamment pour que les modèles isolent bien son effet. `` |
| draft | `dive.unmeasured` | `` How much its spend varies on its own couldn't be measured from the data. `` | `` Les données n'ont pas permis de mesurer à quel point ses dépenses varient indépendamment. `` |
| draft | `dive.few_levels` | `` It ran at too few spend levels to trace the shape of its curve. `` | `` Trop peu de niveaux de dépenses différents pour tracer la forme de sa courbe. `` |
| draft | `dive.not_checked` | `` The data checks weren't part of this report, so how well its effect can be separated is unknown. `` | `` Les contrôles des données ne faisaient pas partie de ce rapport : on ne sait donc pas dans quelle mesure son effet peut être isolé. `` |
| draft | `dive.moves` | `` Moves with {names}: flight them apart to separate their effects. ``<br>flight them apart: run them in different weeks | `` Évolue avec {names} : diffusez-les à des semaines différentes pour séparer leurs effets. `` |
| draft | `dive.many` | `` {n, spell} channels, including {a} and {b} `` | `` {n, spell} canaux, dont {a} et {b} `` |
| draft | `dive.kicker` | `` CHANNEL DEEP DIVE · {i} OF {n} `` | `` ANALYSE PAR CANAL · {i} SUR {n} `` |
| draft | `dive.kicker_grade` | `` CHANNEL DEEP DIVE · {i} OF {n} · THE GRADE `` | `` ANALYSE PAR CANAL · {i} SUR {n} · LE NIVEAU DE PREUVE `` |
| draft | `dive.test_note` | `` For a test of {name}, {no_design}. ``<br>no_design: no design tried reaches the 80% target | `` Pour un test {name}, {no_design}. `` |
| draft | `dive.headline` | `` {name} returns {range} per {one}, {where, select, above {above profit breakeven in every model} no_revenue {below revenue breakeven in every model} below {below profit breakeven in every model} other {around profit breakeven}}{graded, select, true {; {word} ({grade})} other {}}. ``<br>word: the grade's word, such as Unclear | `` {name} rapporte {range} pour {one}, {where, select, above {au-dessus du seuil de rentabilité dans tous les modèles} no_revenue {moins que son coût en chiffre d'affaires dans tous les modèles} below {sous le seuil de rentabilité dans tous les modèles} other {autour du seuil de rentabilité}}{graded, select, true { ; {word} ({grade})} other {}}. `` |
| draft | `dive.perf_above` | `` Clears profit breakeven ({be}) in every model. `` | `` Dépasse le seuil de rentabilité ({be}) dans tous les modèles. `` |
| draft | `dive.perf_no_revenue` | `` Doesn't earn back its cost in revenue in any model. `` | `` Ne récupère son coût en chiffre d'affaires dans aucun modèle. `` |
| draft | `dive.perf_below` | `` Earns back its cost in revenue in some models but not its profit {margin}. `` | `` Récupère son coût en chiffre d'affaires dans certains modèles, mais pas en profit {margin}. `` |
| draft | `dive.perf_below_every` | `` Earns back its cost in revenue in every model, but doesn't turn a profit {margin}. `` | `` Récupère son coût en chiffre d'affaires dans tous les modèles, mais ne dégage pas de profit {margin}. `` |
| draft | `dive.perf_around` | `` Clears profit breakeven in some models but not others. `` | `` Dépasse le seuil de rentabilité dans certains modèles, mais pas dans d'autres. `` |
| draft | `dive.spend` | `` Spend, whole period `` | `` Dépenses, toute la période `` |
| draft | `dive.driven` | `` Revenue driven `` | `` Chiffre d'affaires généré `` |
| draft | `dive.driven_sub` | `` {n, plural, =1 {one model} other {range of the {n, spell} models}} `` | `` {n, plural, =1 {un modèle} other {étendue des {n, spell} modèles}} `` |
| draft | `dive.next_sub` | `` middle of the models `` | `` milieu des modèles `` |
| draft | `dive.on_air` | `` Weeks on air `` | `` Semaines de diffusion `` |
| draft | `dive.levels` | `` {n} distinct spend levels `` | `` {n} niveaux de dépenses distincts `` |
| draft | `dive.not_graded` | `` Not graded: this report has no evidence grade for this channel yet. `` | `` Sans niveau : ce rapport n'a pas encore de niveau de preuve pour ce canal. `` |
| draft | `dive.raise` | `` To raise the grade: {action}. `` | `` Pour relever ce niveau : {action}. `` |
| draft | `dive.reasons` | `` {label}: {reasons} `` | `` {label} : {reasons} `` |
| draft | `dive.word` | `` {word} ({grade}). `` | `` {word} ({grade}). `` |
| draft | `dive.next_page` | `` The next page shows the four questions behind this grade. `` | `` La page suivante montre les quatre questions derrière ce niveau. `` |
| draft | `dive.regions` | `` Highest in {high} ({high_value}), lowest in {low} ({low_value}), across {n} regions. `` | `` Maximum : {high} ({high_value}) ; minimum : {low} ({low_value}), sur {n} régions. `` |
| draft | `dive.all_regions` | `` All regions `` | `` Toutes les régions `` |
| draft | `dive.vendor` | `` Vendor `` | `` Fournisseur `` |
| draft | `dive.funnel` | `` Funnel: {list} `` | `` Funnel : {list} `` |
| draft | `dive.no_next` | `` No marginal return exported. `` | `` Aucun rendement marginal exporté. `` |
| draft | `dive.next_low` | `` The next {one_more} returns {next}, under half the average {average}: spend is well into diminishing returns{tail, select, weak {, but this channel is {graded}} likely {, probably} other {}}. `` | `` {one_more} de plus rapporte {next}, moins de la moitié de la moyenne ({average}) : les rendements sont déjà nettement décroissants{tail, select, weak {, mais ce canal est {graded}} likely {, probablement} other {}}. `` |
| draft | `dive.next_flat` | `` The next {one_more} returns {next} against an average of {average}: returns are flattening{tail, select, weak {, but this channel is {graded}} likely {, probably} other {}}. `` | `` {one_more} de plus rapporte {next}, contre {average} en moyenne : les rendements fléchissent{tail, select, weak {, mais ce canal est {graded}} likely {, probablement} other {}}. `` |
| draft | `dive.next_zero` | `` The next {one_more} returns {next}{same, select, true {, and so does the average} other { and the average is {average}}}: nothing here shows room to grow. ``<br>a channel with a return of about zero or below it; same: the two figures print alike | `` {one_more} de plus rapporte {next}{same, select, true {, comme la moyenne} other {, contre {average} en moyenne}} : rien n'indique ici une marge de progression. `` |
| draft | `dive.next_room` | `` The next {one_more} returns {next}, at or above the average {average} (the models' middles differ): room to grow{tail, select, weak {, but this channel is {graded}} likely {, probably} other {}}. `` | `` {one_more} de plus rapporte {next}, autant ou plus que la moyenne ({average} ; les milieux des modèles diffèrent) : il reste une marge de progression{tail, select, weak {, mais ce canal est {graded}} likely {, probablement} other {}}. `` |
| draft | `dive.use_A` | `` Use it to move budget. `` | `` À utiliser pour déplacer du budget. `` |
| draft | `dive.use_B` | `` Use it to move budget, within the bands. `` | `` À utiliser pour déplacer du budget, dans les bornes. `` |
| draft | `dive.use_C` | `` Use to choose tests, not to move budget. `` | `` À utiliser pour choisir des tests, pas pour déplacer du budget. `` |
| draft | `dive.use_D` | `` Test before acting on it. `` | `` À tester avant d'agir. `` |
| draft | `dive.use_none` | `` Use to choose tests. `` | `` À utiliser pour choisir des tests. `` |
| draft | `dive.breakeven` | `` Profit breakeven: {be} revenue per {one} {margin}. `` | `` Seuil de rentabilité : {be} de chiffre d'affaires pour {one} {margin}. `` |
| draft | `dive.weekly_regions` | `` Weekly spend by region `` | `` Dépenses hebdomadaires par région `` |
| draft | `dive.weekly_one` | `` Weekly spend `` | `` Dépenses hebdomadaires `` |
| draft | `dive.weekly` | `` Weekly spend, all regions `` | `` Dépenses hebdomadaires, toutes régions `` |
| draft | `dive.curve_note` | `` Spend ({currency, select, none {} other {{currency}, }}whole period) → revenue driven, each model's mean curve. `` | `` Dépenses ({currency, select, none {} other {{currency}, }}toute la période) → chiffre d'affaires généré, courbe moyenne de chaque modèle. `` |
| draft | `dive.performance` | `` PERFORMANCE `` | `` PERFORMANCE `` |
| draft | `dive.saturation` | `` SATURATION `` | `` SATURATION `` |
| draft | `dive.data` | `` DATA `` | `` DONNÉES `` |
| draft | `dive.by_model` | `` Return per {one} by model `` | `` Rendement pour {one} par modèle `` |
| draft | `dive.by_region` | `` Return by region `` | `` Rendement par région `` |
| draft | `dive.curve` | `` Response curve `` | `` Courbe de réponse `` |
| draft | `a10.kicker` | `` A10 · PRICE, PROMOTION & AVAILABILITY `` | `` A10 · PRIX, PROMOTION ET DISPONIBILITÉ `` |
| draft | `a10.headline` | `` How price, promotion and availability will be shown once the driver export is validated. `` | `` Comment le prix, la promotion et la disponibilité seront présentés une fois l'export des facteurs validé. `` |
| draft | `a10.driver` | `` Driver `` | `` Facteur `` |
| draft | `a10.effect` | `` Effect `` | `` Effet `` |
| draft | `a10.range` | `` 90% range `` | `` Intervalle à 90 % `` |
| draft | `a10.means` | `` What it means `` | `` Ce que cela signifie `` |
| draft | `a10.price` | `` Price `` | `` Prix `` |
| draft | `a10.price_text` | `` A 1% price rise costs about {x} of revenue `` | `` Une hausse de prix de 1 % coûte environ {x} du chiffre d'affaires `` |
| draft | `a10.promotion` | `` Promotion depth `` | `` Profondeur de promotion `` |
| draft | `a10.promotion_text` | `` Each extra point of discount adds {x} of revenue `` | `` Chaque point de remise supplémentaire ajoute {x} de chiffre d'affaires `` |
| draft | `a10.availability` | `` On-shelf availability `` | `` Disponibilité en rayon `` |
| draft | `a10.availability_text` | `` Each point of availability is worth {x} of revenue `` | `` Chaque point de disponibilité représente {x} du chiffre d'affaires `` |
| draft | `a10.distribution` | `` Distribution `` | `` Distribution `` |
| draft | `a10.distribution_text` | `` 1% more stores carrying the product adds {x} `` | `` 1 % de magasins en plus qui vendent le produit ajoute {x} `` |
| draft | `a10.competitors` | `` Competitor media `` | `` Médias des concurrents `` |
| draft | `a10.competitors_text` | `` Doubling competitor spend costs about {x} of revenue `` | `` Un doublement des dépenses des concurrents coûte environ {x} du chiffre d'affaires `` |
| draft | `a10.awareness` | `` Brand awareness `` | `` Notoriété de la marque `` |
| draft | `a10.awareness_text` | `` Each awareness point adds {x} of revenue `` | `` Chaque point de notoriété ajoute {x} de chiffre d'affaires `` |
| draft | `a10.footnote` | `` Effects will come from the same models that measure media, so media is credited only after these drivers are accounted for. Each row will carry the agreement of the models, as the channel grades do. `` | `` Les effets viendront des mêmes modèles que ceux qui mesurent les médias : les médias ne sont donc crédités qu'une fois ces facteurs pris en compte. Chaque ligne indiquera l'accord entre les modèles, comme les niveaux de preuve des canaux. `` |
| draft | `a11.kicker` | `` A11 · EFFECTIVENESS VS COST `` | `` A11 · EFFICACITÉ ET COÛT `` |
| draft | `a11.earns` | `` {name} earns its cost back `` | `` {name} récupère son coût `` |
| draft | `a11.unclear` | `` {name}'s return is still unclear `` | `` le rendement de {name} reste incertain `` |
| draft | `a11.missing` | `` {name} isn't graded ``<br>a channel that some model lacks | `` {name} n'a pas de niveau de preuve `` |
| draft | `a11.returns` | `` {name} returns {value} per {one} `` | `` {name} rapporte {value} pour {one} `` |
| draft | `a11.headline` | `` {names, cap} {n, plural, one {buys} other {buy}} the most expensive impressions; {parts}. `` | `` Impressions les plus chères : {names} ; {parts}. `` |
| draft | `a11.cost` | `` COST PER 1,000 IMPRESSIONS{unit} ``<br>unit: a currency in brackets with its space, or nothing | `` COÛT POUR 1 000 IMPRESSIONS{unit} `` |
| draft | `a11.revenue` | `` REVENUE PER 1,000 IMPRESSIONS (middle model) `` | `` CHIFFRE D'AFFAIRES POUR 1 000 IMPRESSIONS (modèle médian) `` |
| draft | `a11.footnote` | `` Return per {one} = revenue per 1,000 impressions ÷ cost per 1,000 impressions: a channel can lose return because it got pricier (left) or because each impression worked less (right). Impressions from the media detail file; CRM counts messages sent. `` | `` Rendement pour {one} = chiffre d'affaires pour 1 000 impressions ÷ coût pour 1 000 impressions : le rendement d'un canal peut baisser parce qu'il coûte plus cher (à gauche) ou parce que chaque impression agit moins (à droite). Impressions issues du fichier de détail média ; pour le CRM, messages envoyés. `` |
| draft | `a12.kicker` | `` A12 · VENDORS `` | `` A12 · FOURNISSEURS `` |
| draft | `a12.headline` | `` {n, spell, cap} of {total} vendor-channel buys carry {share} of spend; returns are measured by channel, so vendor choices should be tested, not ranked from these models. `` | `` {n, spell, cap} achats sur {total} (fournisseur et canal) concentrent {share} des dépenses ; les rendements sont mesurés par canal : le choix des fournisseurs doit donc être testé, et non classé à partir de ces modèles. `` |
| draft | `a12.spend` | `` Spend `` | `` Dépenses `` |
| draft | `a12.share` | `` Share of media `` | `` Part des médias `` |
| draft | `a12.cpm` | `` CPM{unit} `` | `` CPM{unit} `` |
| draft | `a12.grade` | `` Channel grade `` | `` Niveau du canal `` |
| draft | `a12.footnote` | `` Spend over the whole period, from the media detail file. `` | `` Dépenses sur toute la période, d'après le fichier de détail média. `` |
| draft | `a13.kicker` | `` A13 · CREATIVE & MESSAGE `` | `` A13 · CRÉATION ET MESSAGE `` |
| draft | `a13.headline` | `` {themes, cap} creative split the {names} budgets; their separate returns need the creative-level export. ``<br>themes: brand story and offer-led | `` Répartition des budgets {names} par type de création : {themes} ; leurs rendements séparés demandent l'export par création. `` |
| draft | `a13.footnote` | `` Spend by message theme from the media detail file. Rapid MMM's hierarchical engine can estimate returns by creative; that export is stage 2 of this report. `` | `` Dépenses par thème de message, d'après le fichier de détail média. Le moteur hiérarchique de Rapid MMM peut estimer les rendements par création ; cet export est l'étape 2 de ce rapport. `` |
| draft | `a14.kicker` | `` A14 · RETURNS BY CREATIVE `` | `` A14 · RENDEMENT PAR CRÉATION `` |
| draft | `a14.headline` | `` How returns by creative will be shown once the creative export is validated. `` | `` Comment les rendements par création seront présentés une fois l'export par création validé. `` |
| draft | `a14.row` | `` {channel, select, tv {TV} other {Online video}} · {theme} ``<br>an example channel and its message | `` {channel, select, tv {TV} other {Vidéo en ligne}} · {theme} `` |
| draft | `a14.how` | `` How it's built `` | `` Construction `` |
| draft | `a14.how_text` | `` The hierarchical engine splits each channel by creative or message theme, sharing strength across them. `` | `` Le moteur hiérarchique découpe chaque canal par création ou par thème de message, en partageant l'information entre eux. `` |
| draft | `a14.grades` | `` Grades `` | `` Niveaux de preuve `` |
| draft | `a14.grades_text` | `` Each creative gets its own grade; creatives that always ran together are flagged, not ranked. `` | `` Chaque création reçoit son propre niveau ; les créations toujours diffusées ensemble sont signalées, et non classées. `` |
| draft | `a14.use` | `` Use `` | `` Utilisation `` |
| draft | `a14.use_text` | `` Shift weight between creatives within a channel before moving budget between channels. `` | `` Rééquilibrer les créations au sein d'un canal avant de déplacer du budget entre canaux. `` |
| draft | `a14.status` | `` Status `` | `` État `` |
| draft | `a14.status_text` | `` The split model exists; its export to the report is stage 2, and these rows go live only when it passes validation. `` | `` Le modèle par création existe ; son export vers le rapport est l'étape 2, et ces lignes ne seront actives qu'une fois la validation passée. `` |
| draft | `a15.kicker` | `` A15 · EXPERIMENTS REGISTER `` | `` A15 · REGISTRE DES TESTS `` |
| draft | `a15.as_check` | `` Used in the grades only as a check on the models. It couldn't be used to adjust them, so no model was adjusted to it. ``<br>it: a test | `` Utilisé dans les niveaux de preuve uniquement pour vérifier les modèles. Il n'a pas pu servir à les ajuster : aucun modèle n'a donc été ajusté sur ce test. `` |
| draft | `a15.set_aside` | `` Set aside in the registry; not used to adjust the models. `` | `` Écarté dans le registre ; non utilisé pour ajuster les modèles. `` |
| draft | `a15.zero` | `` Its 90% range includes zero. `` | `` Son intervalle à 90 % contient zéro. `` |
| draft | `a15.drifted` | `` The region drifted {drift} against the others before the test. `` | `` La région avait dérivé de {drift} par rapport aux autres avant le test. `` |
| draft | `a15.no_grades` | `` Not graded: this report has no evidence grades yet, so the test isn't used as evidence. `` | `` Sans niveau : ce rapport n'a pas encore de niveaux de preuve, le test ne sert donc pas de preuve. `` |
| draft | `a15.used` | `` Used as evidence in the grades. `` | `` Sert de preuve dans les niveaux. `` |
| draft | `a15.flagged` | `` Its readout is flagged for review, so it holds the channel's grade down. `` | `` Son résultat est signalé pour vérification : il limite donc le niveau du canal. `` |
| draft | `a15.imprecise` | `` Its result is too imprecise to confirm a model, so it raises no grade. `` | `` Son résultat est trop imprécis pour confirmer un modèle : il ne relève donc aucun niveau. `` |
| draft | `a15.no_direction` | `` The models predict no clear effect for this test, so it can't confirm them and raises no grade. `` | `` Les modèles ne prévoient aucun effet net pour ce test : il ne peut donc pas les confirmer et ne relève aucun niveau. `` |
| draft | `a15.adjusted` | `` At least one model was adjusted to it. ``<br>it: a test | `` Au moins un modèle a été ajusté sur ce test. `` |
| draft | `a15.cant_count` | `` Not used as evidence: this test can't count, because {why, select, outcome {it measured something other than what the models explain} currency {it is in another currency than the models} methods_disagree {the two methods that read it disagree} other {its own checks failed}}. `` | `` Ne sert pas de preuve : ce test ne peut pas compter, car {why, select, outcome {il a mesuré autre chose que ce que les modèles expliquent} currency {il est dans une autre devise que les modèles} methods_disagree {les deux méthodes qui le lisent se contredisent} other {ses propres vérifications ont échoué}}. `` |
| draft | `a15.cant_count_some` | `` For at least one other model it can't count, because {why, select, outcome {it measured something other than what that model explains} currency {it is in another currency than that model} methods_disagree {the two methods that read it disagree} other {its own checks failed}}. ``<br>it: a test | `` Pour au moins un autre modèle, il ne peut pas compter, car {why, select, outcome {il a mesuré autre chose que ce que ce modèle explique} currency {il est dans une autre devise que ce modèle} methods_disagree {les deux méthodes qui le lisent se contredisent} other {ses propres vérifications ont échoué}}. `` |
| draft | `a15.not_analysed` | `` Not used as evidence: the test hasn't been analysed yet. `` | `` Ne sert pas de preuve : le test n'a pas encore été analysé. `` |
| draft | `a15.factorial` | `` Not used as evidence: the grades read tests of one channel at a time, and this test measures two together. `` | `` Ne sert pas de preuve : les niveaux lisent les tests d'un seul canal à la fois, et ce test en mesure deux ensemble. `` |
| draft | `a15.not_compared` | `` Not used as evidence: the grades couldn't compare this test with the models. `` | `` Ne sert pas de preuve : ce test n'a pas pu être comparé aux modèles. `` |
| draft | `a15.test` | `` Test `` | `` Test `` |
| draft | `a15.start` | `` Start ``<br>a column's heading: the day the test started | `` Début `` |
| draft | `a15.lift` | `` Lift (90% range) `` | `` Effet (intervalle à 90 %) `` |
| draft | `a15.why` | `` Why `` | `` Pourquoi `` |
| draft | `a15.weeks` | `` {n} weeks `` | `` {n} semaines `` |
| draft | `a15.is_used` | `` USED `` | `` UTILISÉ `` |
| draft | `a15.is_not_graded` | `` NOT GRADED `` | `` SANS NIVEAU `` |
| draft | `a15.is_set_aside` | `` SET ASIDE `` | `` ÉCARTÉ `` |
| draft | `a15.is_not_used` | `` NOT USED `` | `` NON UTILISÉ `` |
| draft | `a15.headline_ungraded` | `` {n, spell, cap} {n, plural, one {test} other {tests}} registered: {aside, spell} set aside, and none used as evidence yet because the channels aren't graded. `` | `` {n, spell, cap} {n, plural, one {test enregistré} other {tests enregistrés}} : {aside, spell} {aside, plural, one {écarté} other {écartés}}, et aucun ne sert encore de preuve, car les canaux n'ont pas de niveau. `` |
| draft | `a15.headline` | `` {n, spell, cap} {n, plural, one {test} other {tests}} registered: {used, spell} used as evidence{unused, plural, =0 { and {aside, spell} set aside} other {, {aside, spell} set aside and {unused, spell} not used}}. `` | `` {n, spell, cap} {n, plural, one {test enregistré} other {tests enregistrés}} : {used, spell} {used, plural, one {sert} other {servent}} de preuve{unused, plural, =0 { et {aside, spell} {aside, plural, one {est écarté} other {sont écartés}}} other {, {aside, spell} {aside, plural, one {est écarté} other {sont écartés}} et {unused, spell} {unused, plural, one {n'est pas utilisé} other {ne sont pas utilisés}}}}. `` |
| draft | `a15.read_all` | `` Every test is read with two methods. `` | `` Chaque test est lu avec deux méthodes. `` |
| draft | `a15.read_none` | `` {n, plural, one {The test is read with the one method its record names.} other {Each test is read with the one method its record names.}} `` | `` {n, plural, one {Le test est lu avec la seule méthode que son enregistrement indique.} other {Chaque test est lu avec la seule méthode que son enregistrement indique.}} `` |
| draft | `a15.read_some` | `` {some, spell, cap} of {n, spell} tests {some, plural, one {is} other {are}} read with two methods; the others with one. `` | `` {some, spell, cap} {some, plural, one {test} other {tests}} sur {n, spell} {some, plural, one {est lu} other {sont lus}} avec deux méthodes ; les autres avec une seule. `` |
| draft | `a15.drift_all` | `` {n, plural, one {The test is checked for regions drifting apart before it started.} other {Every test is checked for regions drifting apart before it started.}} `` | `` {n, plural, one {Une éventuelle dérive entre régions avant le début du test a été recherchée.} other {Pour chaque test, une éventuelle dérive entre régions avant son début a été recherchée.}} `` |
| draft | `a15.drift_none` | `` No test could be checked for regions drifting apart before it started. `` | `` Pour aucun test, une éventuelle dérive entre régions avant son début n'a pu être recherchée. `` |
| draft | `a15.drift_some` | `` {some, spell, cap} of {n, spell} tests {some, plural, one {is checked for regions drifting apart before it started} other {are checked for regions drifting apart before they started}}. `` | `` Une éventuelle dérive entre régions avant le début a été recherchée pour {some, spell} {some, plural, one {test} other {tests}} sur {n, spell}. `` |
| draft | `a15.aside_note` | `` A test set aside stays on record but never moves a model. `` | `` Un test écarté reste enregistré, mais n'influence jamais un modèle. `` |
| draft | `a16.kicker` | `` A16 · DATA CHECKS `` | `` A16 · CONTRÔLES DES DONNÉES `` |
| draft | `a16.blocked` | `` The data failed a basic check, so every grade is capped at D until the data are fixed and the models refitted. `` | `` Les données n'ont pas passé un contrôle de base : tous les niveaux sont plafonnés à D tant que les données ne sont pas corrigées et les modèles réajustés. `` |
| draft | `a16.none` | `` None of the {n, spell} channels is held back by its data: each varies on its own, at enough spend levels to trace a curve. Each channel's deep dive names what holds its grade. `` | `` Aucun des {n, spell} canaux n'est limité par ses données : chacun varie indépendamment, à assez de niveaux de dépenses pour tracer une courbe. L'analyse de chaque canal indique ce qui limite son niveau. `` |
| draft | `a16.moves` | `` {names} {n, plural, one {moves} other {move}} with other channels `` | `` {names} {n, plural, one {évolue} other {évoluent}} avec d'autres canaux `` |
| draft | `a16.little` | `` {n, plural, one {{names}'s spend didn't vary enough on its own} other {{names} didn't vary enough on their own}} `` | `` les dépenses de {names} n'ont pas assez varié indépendamment `` |
| draft | `a16.few` | `` {names} ran at too few spend levels to trace {n, plural, one {its curve} other {their curves}} `` | `` {names} {n, plural, one {a eu} other {ont eu}} trop peu de niveaux de dépenses pour tracer {n, plural, one {sa courbe} other {leurs courbes}} `` |
| draft | `a16.headline` | `` The data holds back {n, spell} of {total, spell} channels: {parts}. Tests or planned changes in spend would separate them. `` | `` Les données limitent {n, spell} {n, plural, one {canal} other {canaux}} sur {total, spell} : {parts}. Des tests ou des variations planifiées des dépenses permettraient de les isoler. `` |
| draft | `a16.levels` | `` Spend levels `` | `` Niveaux de dépenses `` |
| draft | `a16.variation` | `` Variation (CV) ``<br>CV: coefficient of variation | `` Variation (CV) `` |
| draft | `a16.high_weeks` | `` Runs in high-sales weeks `` | `` Actif en fortes ventes `` |
| draft | `a16.moves_with` | `` Moves with `` | `` Évolue avec `` |
| draft | `a16.grade` | `` Grade `` | `` Niveau `` |
| draft | `a16.yes` | `` yes `` | `` oui `` |
| draft | `a16.no` | `` no `` | `` non `` |
| draft | `a16.footnote_one` | `` Weeks on air and variation from the grades' check that the data can separate each channel (coefficient of variation over the weeks on air); spend levels from the hierarchical engine's curve-shape check. Checks run before any model is fitted, so the grades can't be tuned after the fact. `` | `` Semaines de diffusion et variation : contrôle des niveaux de preuve vérifiant que les données permettent d'isoler chaque canal (coefficient de variation sur les semaines de diffusion) ; niveaux de dépenses : contrôle de forme des courbes du moteur hiérarchique. Les contrôles sont faits avant tout ajustement de modèle : les niveaux ne peuvent donc pas être réglés après coup. `` |
| draft | `a16.footnote` | `` Weeks on air and variation from the grades' check that the data can separate each channel (within-region coefficient of variation); spend levels from the hierarchical engine's curve-shape check. Checks run before any model is fitted, so the grades can't be tuned after the fact. `` | `` Semaines de diffusion et variation : contrôle des niveaux de preuve vérifiant que les données permettent d'isoler chaque canal (coefficient de variation au sein des régions) ; niveaux de dépenses : contrôle de forme des courbes du moteur hiérarchique. Les contrôles sont faits avant tout ajustement de modèle : les niveaux ne peuvent donc pas être réglés après coup. `` |
| draft | `a17.kicker` | `` A17 · MODEL HEALTH `` | `` A17 · FIABILITÉ DES MODÈLES `` |
| draft | `a17.not_applicable` | `` not applicable `` | `` sans objet `` |
| draft | `a17.not_recorded` | `` not recorded `` | `` non enregistré `` |
| draft | `a17.undefined` | `` undefined `` | `` indéfini `` |
| draft | `a17.model` | `` Model `` | `` Modèle `` |
| draft | `a17.status` | `` Status `` | `` Statut `` |
| draft | `a17.verdict` | `` Verdict `` | `` Verdict `` |
| draft | `a17.vs` | `` Against no media ``<br>a column: does the model predict better than a forecast with no media | `` Vs sans médias `` |
| draft | `a17.vs_better` | `` Better `` | `` Meilleur `` |
| draft | `a17.vs_same` | `` No better `` | `` Pas meilleur `` |
| draft | `a17.vs_worse` | `` Worse `` | `` Moins bon `` |
| draft | `a17.vs_apart` | `` Not compared `` | `` Non comparé `` |
| draft | `a17.rhat` | `` Max R-hat `` | `` R-hat max. `` |
| draft | `a17.divergences` | `` Divergences `` | `` Divergences `` |
| draft | `a17.roi` | `` Media revenue per {one} (90%) `` | `` CA des médias pour {one} (90 %) `` |
| draft | `a17.another` | `` {model} (another fit) `` | `` {model} (autre ajustement) `` |
| draft | `a17.failing` | `` Fails {checks} `` | `` Échec : {checks} `` |
| draft | `a17.standard` | `` the standard ``<br>after Fails, when no single check is named | `` la norme `` |
| draft | `a17.no_diagnostics` | `` Health unknown: no diagnostics to judge `` | `` Fiabilité inconnue : aucun diagnostic à évaluer `` |
| draft | `a17.left_out` | `` left out, not shown `` | `` exclu, non affiché `` |
| draft | `a17.lead_all` | `` {n, spell, cap} {n, plural, one {model passes} other {models pass}} the shared health standard `` | `` {n, spell, cap} {n, plural, one {modèle atteint} other {modèles atteignent}} la norme de fiabilité commune `` |
| draft | `a17.lead_none` | `` {n, spell, cap} {n, plural, one {model is} other {models are}} usable with caution under the shared health standard `` | `` {n, spell, cap} {n, plural, one {modèle est utilisable} other {modèles sont utilisables}} avec prudence selon la norme de fiabilité commune `` |
| draft | `a17.lead_some` | `` {passed, spell, cap} of {n, spell} models {passed, plural, one {passes} other {pass}} the shared health standard and the {rest, plural, one {other is} other {rest are}} usable with caution `` | `` {passed, spell, cap} {passed, plural, one {modèle} other {modèles}} sur {n, spell} {passed, plural, one {atteint} other {atteignent}} la norme de fiabilité commune et {rest, plural, one {l'autre est utilisable} other {les autres sont utilisables}} avec prudence `` |
| draft | `a17.headline` | `` {lead}. `` | `` {lead}. `` |
| draft | `a17.headline_out` | `` {lead}; {n, spell} {n, plural, one {fails and is} other {fail and are}} left out of every number in this report. `` | `` {lead} ; {n, spell} {n, plural, one {échoue et est exclu} other {échouent et sont exclus}} de tous les chiffres de ce rapport. `` |
| draft | `a17.headline_gone` | `` {lead}; {gone}, so {n, plural, one {it is} other {they are}} left out of every number in this report. `` | `` {lead} ; {gone} : {n, plural, one {il est donc exclu} other {ils sont donc exclus}} de tous les chiffres de ce rapport. `` |
| draft | `a17.fail` | `` {n, spell} {n, plural, one {fails} other {fail}} `` | `` {n, spell} {n, plural, one {échoue} other {échouent}} `` |
| draft | `a17.unknown` | `` {n, spell} {n, plural, one {has} other {have}} no health checks to judge `` | `` {n, spell} {n, plural, one {n'a} other {n'ont}} aucun contrôle de fiabilité à évaluer `` |
| draft | `a17.footnote` | `` Standard: R-hat ≤ {pass} passes, ≤ {review} needs review, above fails, and undefined R-hat fails the convergence check; divergences in under 1% of the model's samples. A model that fails is never shown as a number, because a number on a page gets quoted. `` | `` Norme : R-hat ≤ {pass} accepté, ≤ {review} à revoir, au-dessus échec ; un R-hat indéfini échoue au contrôle de convergence ; divergences dans moins de 1 % des échantillons du modèle. Un modèle qui échoue n'est jamais présenté sous forme de chiffre, car un chiffre publié finit par être cité. `` |
| draft | `a17.regions` | `` Regions: the model is missing a region that is in its data. Before version 0.12.3, a region coded NA was read as a blank cell. Its totals and returns are wrong until it is refitted with 0.12.3 or later. `` | `` Régions : il manque au modèle une région présente dans ses données. Avant la version 0.12.3, une région codée NA était lue comme une cellule vide. Ses totaux et ses rendements restent faux tant qu'il n'est pas réajusté avec la version 0.12.3 ou une version ultérieure. `` |
| draft | `a17.weeks` | `` Missing weeks: {models} {n, plural, one {was} other {were}} fitted on data with rows missing for some weeks, so totals and returns may be wrong until the data are corrected and the {n, plural, one {model is} other {models are}} fitted again. `` | `` Semaines manquantes : {models} {n, plural, one {a été ajusté} other {ont été ajustés}} sur des données où il manque des lignes pour certaines semaines ; les totaux et les rendements peuvent donc être faux tant que les données ne sont pas corrigées et {n, plural, one {le modèle réajusté} other {les modèles réajustés}}. `` |
| draft | `a17.data_check` | `` Data check: {model} was fitted although the check found a problem in its data: {problem}. Reason given: "{reason}". Read its results with caution. `` | `` Contrôle des données : {model} a été ajusté alors que le contrôle avait trouvé un problème dans ses données : {problem}. Raison donnée : « {reason} ». Lisez ses résultats avec prudence. `` |
| draft | `a17.data_check_this` | `` This model was fitted although the check found a problem in its data: {problem}. Reason given: "{reason}". Read its results with caution. `` | `` Ce modèle a été ajusté alors que le contrôle avait trouvé un problème dans ses données : {problem}. Raison donnée : « {reason} ». Lisez ses résultats avec prudence. `` |
| draft | `a17.data_check_history` | `` only {n, plural, one {# week} other {# weeks}} of history, too few to tell the season from media `` | `` seulement {n, plural, one {# semaine} other {# semaines}} d'historique, trop peu pour distinguer la saison de l'effet des médias `` |
| draft | `a17.data_check_no_spend` | `` no spend in any week for {channels} `` | `` aucune dépense, quelle que soit la semaine, pour {channels} `` |
| draft | `a17.data_check_spend` | `` {channel} spend `` | `` dépenses {channel} `` |
| draft | `a17.data_check_spend_in` | `` {channel} spend in {region} `` | `` dépenses {channel} (région : {region}) `` |
| draft | `a17.data_check_spike` | `` {spend}, where one week is larger than all the others put together `` | `` {spend}, où une semaine dépasse le total de toutes les autres `` |
| draft | `a17.data_check_zero` | `` {outcome} of zero in {n, plural, one {# row} other {# rows}} `` | `` {outcome} nul sur {n, plural, one {# ligne} other {# lignes}} `` |
| draft | `a17.definition` | `` What each verdict means, in version {version}. ``<br>a link to the page that defines them | `` Ce que signifie chaque verdict, dans la version {version} (page en anglais). `` |
| draft | `a17.media` | `` Against no media: `` | `` Face à une prévision sans médias : `` |
| draft | `a17.media_same` | `` {model} predicts the weeks left out of the fit no better than a forecast with no media (average error {error}, against {other}), so its media effects add little to the fit. Read its returns with caution. `` | `` {model} ne prédit pas les semaines exclues de l'ajustement mieux qu'une prévision sans médias (erreur moyenne {error}, contre {other}) ; ses effets média apportent donc peu à l'ajustement. Lisez ses rendements avec prudence. `` |
| draft | `a17.media_worse` | `` {model} predicts the weeks left out of the fit worse than a forecast with no media (average error {error}, against {other}). Its media effects don't help it predict, so don't rely on its returns until that is explained. `` | `` {model} prédit les semaines exclues de l'ajustement moins bien qu'une prévision sans médias (erreur moyenne {error}, contre {other}). Ses effets média ne l'aident pas à prédire : ne vous fiez pas à ses rendements tant que ce n'est pas expliqué. `` |
| draft | `a17.media_better` | `` {models} {n, plural, one {predicts} other {predict}} the weeks left out of the fit better than a forecast with no media. `` | `` {models} {n, plural, one {prédit} other {prédisent}} les semaines exclues de l'ajustement mieux qu'une prévision sans médias. `` |
| draft | `a17.media_apart` | `` {models} couldn't be compared with a forecast with no media: {n, plural, one {it was} other {they were}} fitted on other data, left out other weeks, or {n, plural, one {has} other {have}} no error recorded for the weeks left out. `` | `` {models} {n, plural, one {n'a} other {n'ont}} pas pu être {n, plural, one {comparé} other {comparés}} à une prévision sans médias : {n, plural, one {il a été ajusté} other {ils ont été ajustés}} sur d'autres données, {n, plural, one {exclut} other {excluent}} d'autres semaines ou {n, plural, one {n'a} other {n'ont}} aucune erreur enregistrée pour les semaines exclues. `` |
| draft | `a17.media_favoured` | `` The comparison slightly favours {models}, whose {n, plural, one {engine had} other {engines had}} already drawn on those weeks. `` | `` La comparaison avantage légèrement {models}, dont {n, plural, one {le moteur s'était déjà appuyé} other {les moteurs s'étaient déjà appuyés}} sur ces semaines. `` |
| draft | `a17.media_rough` | `` The forecast's own fit didn't converge, so the comparison may flatter the models. `` | `` L'ajustement de la prévision n'a pas convergé : la comparaison peut donc flatter les modèles. `` |
| draft | `a17.media_none` | `` {n, plural, one {This model wasn't} other {These models weren't}} checked against a forecast that ignores media, so part of what {n, plural, one {it credits} other {they credit}} to media may be trend or seasonality. `` | `` {n, plural, one {Ce modèle n'a pas été comparé} other {Ces modèles n'ont pas été comparés}} à une prévision qui ignore les médias : une partie de ce {n, plural, one {qu'il attribue} other {qu'ils attribuent}} aux médias peut donc relever de la tendance ou de la saisonnalité. `` |
| draft | `a17.media_none_refit` | `` That check needs the {n, plural, one {model} other {models}} refitted with the last weeks left out. `` | `` Pour cette vérification, {n, plural, one {le modèle doit être réajusté} other {les modèles doivent être réajustés}} en excluant les dernières semaines. `` |
| draft | `a17.robyn` | `` Robyn doesn't sample, so R-hat doesn't apply to it. `` | `` Robyn ne procède pas par échantillonnage : le R-hat ne s'applique donc pas. `` |
| draft | `a18.kicker` | `` A18 · DATA `` | `` A18 · DONNÉES `` |
| draft | `a18.window` | `` {name} test window `` | `` période du test {name} `` |
| draft | `a18.revenue` | `` total revenue ``<br>short labels beside a big figure | `` chiffre d'affaires total `` |
| draft | `a18.spend` | `` media spend `` | `` dépenses média `` |
| draft | `a18.channels` | `` channels modelled `` | `` canaux modélisés `` |
| draft | `a18.regions` | `` regions: {names} `` | `` régions : {names} `` |
| draft | `a18.tests` | `` {n, plural, one {experiment} other {experiments}} registered, {used} used `` | `` {n, plural, one {test enregistré} other {tests enregistrés}}, {used} {used, plural, one {utilisé} other {utilisés}} `` |
| draft | `a18.headline` | `` {weeks} weeks of revenue{regions, plural, =0 {} other { across {regions, spell} {regions, plural, one {region} other {regions}}}}{used, plural, =0 {} other {, with {used, spell} used {used, plural, one {test} other {tests}} inside the window}}. `` | `` {weeks} semaines de chiffre d'affaires{regions, plural, =0 {} =1 { dans une région} other { dans {regions, spell} régions}}{used, plural, =0 {} other {, avec {used, spell} {used, plural, one {test utilisé} other {tests utilisés}} sur la période}}. `` |
| draft | `a18.footnote_one` | `` Weekly revenue, from the data the models were fitted on. `` | `` Chiffre d'affaires hebdomadaire, d'après les données sur lesquelles les modèles ont été ajustés. `` |
| draft | `a18.footnote` | `` Weekly revenue, all regions, from the data the models were fitted on. `` | `` Chiffre d'affaires hebdomadaire, toutes régions, d'après les données sur lesquelles les modèles ont été ajustés. `` |
| draft | `a19.kicker` | `` A19 · METHOD & GLOSSARY `` | `` A19 · MÉTHODE ET GLOSSAIRE `` |
| draft | `a19.headline` | `` How the numbers in this report were made, and what the terms mean. `` | `` Comment ces chiffres ont été obtenus, et ce que signifient les termes. `` |
| draft | `a19.models` | `` {n, spell, cap} {n, plural, one {model} other {models}} `` | `` {n, spell, cap} {n, plural, one {modèle} other {modèles}} `` |
| draft | `a19.models_text` | `` {n, plural, =1 {{names} fits the data.} other {{names} fit the same data. Each makes different assumptions, so agreement means something.}} `` | `` {n, plural, =1 {{names} est ajusté sur les données.} other {{names} sont ajustés sur les mêmes données. Chacun part d'hypothèses différentes : leur accord a donc un sens.}} `` |
| draft | `a19.health` | `` Health first `` | `` La fiabilité d'abord `` |
| draft | `a19.health_text` | `` Every fit must pass one shared standard (R-hat, divergences, effective samples). A model that fails is left out of every number. `` | `` Chaque ajustement doit atteindre une même norme (R-hat, divergences, échantillons effectifs). Un modèle qui échoue est exclu de tous les chiffres. `` |
| draft | `a19.grades` | `` Evidence grades `` | `` Niveaux de preuve `` |
| draft | `a19.scale` | `` A: {a}. B: {b}. C: {c}. D: {d}. ``<br>the four grades' words | `` A : {a}. B : {b}. C : {c}. D : {d}. `` |
| draft | `a19.questions` | `` Each grade answers four questions: did the models pass their checks, can the data separate the channel, do the models agree, and has a test confirmed it. The weakest answer sets the grade. `` | `` Chaque niveau répond à quatre questions : les modèles ont-ils passé leurs contrôles, les données permettent-elles d'isoler le canal, les modèles sont-ils d'accord, et un test l'a-t-il confirmé. La réponse la plus faible fixe le niveau. `` |
| draft | `a19.rules` | `` Grades are set by fixed rules, never by the analyst. `` | `` Les niveaux sont fixés par des règles, jamais par l'analyste. `` |
| draft | `a19.tests` | `` Experiments `` | `` Tests `` |
| draft | `a19.tests_text` | `` Tests are designed to a sizing bar before any spend, read with two methods, and fed back into the models only if they pass the checks. `` | `` Les tests sont dimensionnés selon un seuil fixé avant toute dépense, lus avec deux méthodes, et réinjectés dans les modèles seulement s'ils passent les contrôles. `` |
| draft | `a19.terms` | `` Terms `` | `` Termes `` |
| draft | `a19.per_unit_text` | `` Revenue the channel drove ÷ what it cost, over the period. `` | `` Chiffre d'affaires généré par le canal ÷ son coût, sur la période. `` |
| draft | `a19.next_text` | `` What {spent_in, select, dollars {one more dollar} none {one more unit spent} other {{one} more}} would bring at today's spend. `` | `` Ce que rapporterait {one_more} de plus au niveau de dépenses actuel. `` |
| draft | `a19.range` | `` 90% range `` | `` Intervalle à 90 % `` |
| draft | `a19.range_text` | `` The models give 9-in-10 odds the true value is inside it. `` | `` Les modèles donnent 9 chances sur 10 que la vraie valeur s'y trouve. `` |
| draft | `a19.breakeven` | `` Profit breakeven `` | `` Seuil de rentabilité `` |
| draft | `a19.breakeven_text` | `` Revenue per {one} needed to cover the cost {margin} ({be} = 1 ÷ margin). `` | `` CA pour {one} qui couvre le coût {margin} ({be} = 1 ÷ marge). `` |
| draft | `a19.base` | `` Base `` | `` Base `` |
| draft | `a19.base_text` | `` Revenue the models attribute to everything except paid media. `` | `` Chiffre d'affaires que les modèles attribuent à tout sauf aux médias payants. `` |
| draft | `a19.scenarios` | `` Scenarios `` | `` Scénarios `` |
| draft | `a19.scenarios_text_one` | `` Plans are solved on the models' mean curves within each scenario's bands and the business constraints, then checked against each model's 90% range. Funnel splits use historical shares, not model estimates. `` | `` Les plans sont calculés sur les courbes moyennes des modèles, dans les bornes de chaque scénario et les contraintes de l'entreprise, puis vérifiés par rapport à l'intervalle à 90 % de chaque modèle. Les répartitions par étape du funnel utilisent les parts historiques, et non des estimations des modèles. `` |
| draft | `a19.scenarios_text` | `` Plans are solved on the models' mean curves within each scenario's bands and the business constraints, then checked against each model's 90% range. Funnel and regional splits use historical shares, not model estimates. `` | `` Les plans sont calculés sur les courbes moyennes des modèles, dans les bornes de chaque scénario et les contraintes de l'entreprise, puis vérifiés par rapport à l'intervalle à 90 % de chaque modèle. Les répartitions par étape du funnel et par région utilisent les parts historiques, et non des estimations des modèles. `` |
| draft | `a19.data_note` | `` Data note: {note} `` | `` Note sur les données : {note} `` |

## The dashboard

| | Key | English | Français |
|---|---|---|---|
| draft | `dash.hb` | `` hb (hierarchical Bayes) ``<br>a model's name on the dashboard | `` hb (bayésien hiérarchique) `` |
| draft | `dash.own_words` | `` {text} ``<br>a sentence the modelling software wrote, which stays in English: say so in brackets before it, as in (in English) … | `` (en anglais) {text} `` |
| draft | `dash.labelled` | `` {name}: {text} `` | `` {name} : {text} `` |
| draft | `dash.band_models` | `` range across {n} models (model-selection spread, not a posterior) `` | `` étendue sur {n} modèles (écart de sélection de modèles, et non une loi a posteriori) `` |
| draft | `dash.band_interval` | `` {level} credible interval `` | `` intervalle de crédibilité à {level} `` |
| draft | `dash.gain_models` | `` a gain in {count} of {of} models `` | `` un gain dans {count} modèles sur {of} `` |
| draft | `dash.gain_draws` | `` a gain in {share} of posterior draws `` | `` un gain dans {share} des tirages a posteriori `` |
| draft | `dash.rhat_undefined` | `` undefined for {n, plural, one {# parameter element} other {# parameter elements}}, so the Convergence check fails `` | `` indéfini pour {n, plural, one {# élément de paramètre} other {# éléments de paramètres}} : le contrôle de convergence échoue donc `` |
| draft | `dash.rhat` | `` {value}{named, select, true { ({parameter})} other {}}. Converged at {ok} or below; up to {review} needs a closer look; above {review} fails ``<br>after the label Max R-hat, a sampler's convergence figure | `` {value}{named, select, true { ({parameter})} other {}}. Convergence à {ok} ou moins ; jusqu'à {review}, à examiner de plus près ; au-dessus de {review}, échec `` |
| draft | `dash.bench_better` | `` {who, select, one {{models} predicts} some {{models} predict} all {Every model predicts} other {Both models predict}} the held-out weeks better than a forecast using the same controls but no media: {gains} lower MAPE. `` | `` {who, select, one {{models} prédit} some {{models} prédisent} all {Tous les modèles prédisent} other {Les deux modèles prédisent}} les semaines mises de côté mieux qu'une prévision utilisant les mêmes variables de contrôle mais sans médias : MAPE plus basse ({gains}). `` |
| draft | `dash.bench_gain` | `` {model} {gain} ``<br>one item of {gains} in dash.bench_better: Meridian 21% | `` {model} {gain} `` |
| draft | `dash.bench_weak` | `` {models} {n, plural, one {does} other {do}} not beat a forecast using the same controls but no media: treat their channel results with caution. `` | `` {models} {n, plural, one {ne fait} other {ne font}} pas mieux qu'une prévision utilisant les mêmes variables de contrôle mais sans médias : à lire avec prudence pour les résultats par canal. `` |
| draft | `dash.bench_apart` | `` {models} couldn't be compared with the benchmark ({n, plural, one {its row says} other {their rows say}} why). `` | `` {models} : comparaison à la référence impossible ({n, plural, one {sa ligne indique} other {leurs lignes indiquent}} pourquoi). `` |
| draft | `dash.bench_apart_too` | `` {models} couldn't be compared with it ({n, plural, one {its row says} other {their rows say}} why). ``<br>follows dash.bench_better or dash.bench_weak | `` {models} : comparaison à cette référence impossible ({n, plural, one {sa ligne indique} other {leurs lignes indiquent}} pourquoi). `` |
| draft | `dash.bench_other_files` | `` {model} and the no-media forecast read different files, and nothing shows that they hold the same data. Their errors on the held-out weeks can't be compared. ``<br>the reason in the row of a model marked page.media.not_comparable | `` {model} et la prévision sans médias ont lu des fichiers différents, et rien n'indique qu'ils contiennent les mêmes données. Leurs erreurs sur les semaines mises de côté ne peuvent donc pas être comparées. `` |
| draft | `dash.failed` | `` {model} fails {checks}, so none of its results are on this page. Its checks are under Model health. `` | `` {model} échoue ({checks}) : aucun de ses résultats n'est sur cette page. Ses contrôles sont dans Fiabilité des modèles. `` |
| draft | `dash.shared_standard` | `` the shared health standard `` | `` la norme de fiabilité commune `` |
| draft | `dash.set_aside` | `` Set aside in the registry before calibration. `` | `` Écarté dans le registre avant la calibration. `` |
| draft | `dash.refused.methods_disagree` | `` Its two analysis methods disagree. `` | `` Ses deux méthodes d'analyse ne concordent pas. `` |
| draft | `dash.refused.one_method` | `` Only one analysis method ran, and calibration needs two that agree. `` | `` Une seule méthode d'analyse a été utilisée, et la calibration en demande deux qui concordent. `` |
| draft | `dash.refused.placebo` | `` Its placebo check failed or wasn't complete. `` | `` Son contrôle placebo a échoué ou n'était pas complet. `` |
| draft | `dash.refused.synthetic_control` | `` Its synthetic control failed its own checks. `` | `` Son contrôle synthétique a échoué à ses propres vérifications. `` |
| draft | `dash.refused.spend_missing` | `` Its record leaves out part of the spend it changed. `` | `` Son enregistrement omet une partie des dépenses modifiées. `` |
| draft | `dash.refused.outside_period` | `` Its weeks aren't all in the period the model was fitted on. `` | `` Ses semaines ne sont pas toutes dans la période sur laquelle le modèle a été ajusté. `` |
| draft | `dash.refused.other_regions` | `` Its regions aren't all in the model. `` | `` Ses régions ne sont pas toutes dans le modèle. `` |
| draft | `dash.refused.two_channels` | `` It tested two channels together, which this model can't use. `` | `` Il a testé deux canaux ensemble, ce que ce modèle ne peut pas utiliser. `` |
| draft | `dash.refused.other_currency` | `` It is measured in another currency than the model. `` | `` Il est mesuré dans une autre devise que le modèle. `` |
| draft | `dash.refused.other_outcome` | `` It measured something other than what the model explains. `` | `` Il a mesuré autre chose que ce que le modèle explique. `` |
| draft | `dash.refused.revenue_per_kpi` | `` This model's settings name a column for the revenue of one unit, so no test calibrates it yet. `` | `` Les réglages de ce modèle indiquent une colonne pour le chiffre d'affaires d'une unité : aucun test ne le calibre encore. `` |
| draft | `dash.refused.other_data` | `` It comes from another kind of data than the model. `` | `` Il vient d'un autre type de données que le modèle. `` |
| draft | `dash.refused.go_dark` | `` It switched the channel off, which this model can only use through another calibration method. `` | `` Il a coupé le canal, ce que ce modèle ne peut utiliser qu'avec une autre méthode de calibration. `` |
| draft | `dash.refused.national_spend` | `` The channel's national spend before the test isn't known. `` | `` Les dépenses nationales du canal avant le test ne sont pas connues. `` |
| draft | `dash.refused.direction` | `` Its result and the model's own prediction of it don't agree on direction often enough. `` | `` Son résultat et la prédiction qu'en fait le modèle n'ont pas assez souvent le même sens. `` |
| draft | `dash.refused.other` | `` This model couldn't use it for calibration. `` | `` Ce modèle n'a pas pu l'utiliser pour la calibration. `` |
| draft | `dash.cal.by` | `` calibrated by {tests}, {kinds} ``<br>kinds is one of the next three, or two joined by and | `` calibré par {tests}, {kinds} `` |
| draft | `dash.cal.in_model` | `` in-model `` | `` dans le modèle `` |
| draft | `dash.cal.prior` | `` as a prior `` | `` comme a priori `` |
| draft | `dash.cal.objective` | `` in model selection `` | `` dans la sélection de modèles `` |
| draft | `dash.cal.dated_test` | `` the lift test of {start} to {end} `` | `` le test du {start} au {end} `` |
| draft | `dash.cal.a_test` | `` a lift test `` | `` un test `` |
| draft | `dash.cal.unknown` | `` calibration unknown: the record wasn't carried over when the model was re-exported, so it's graded as if calibrated `` | `` calibration inconnue : la trace n'a pas été reprise lors du réexport du modèle, il est donc évalué comme s'il était calibré `` |
| draft | `dash.cal.refused` | `` refused: no usable test `` | `` refusé : aucun test utilisable `` |
| draft | `dash.cal.off` | `` not calibrated (calibration off for this fit) `` | `` non calibré (calibration désactivée pour cet ajustement) `` |
| draft | `dash.cal.none` | `` not calibrated `` | `` non calibré `` |
| draft | `dash.cal.not_recorded` | `` not recorded `` | `` non enregistré `` |
| draft | `dash.grade` | `` grade {grade} `` | `` niveau {grade} `` |
| draft | `dash.set_by` | `` set by: {reasons} `` | `` fixé par : {reasons} `` |
| draft | `dash.also_limited` | `` also limited by: {reasons} `` | `` aussi limité par : {reasons} `` |
| draft | `dash.raise` | `` to raise it: {action} `` | `` pour le relever : {action} `` |
| draft | `dash.raise_none` | `` no step raises it yet: {action} ``<br>it: a channel's grade; then why, as in the model already has the recommended starting assumptions | `` aucune étape ne le relève pour l'instant : {action} `` |
| draft | `dash.register` | `` {n, spell, cap} {n, plural, one {test} other {tests}} registered: {used, spell} used as evidence{unused, plural, =0 { and {aside, spell} set aside.} other {, {aside, spell} set aside and {unused, spell} not used.}} `` | `` {n, spell, cap} {n, plural, one {test enregistré} other {tests enregistrés}} : {used, spell} {used, plural, one {sert} other {servent}} de preuve{unused, plural, =0 { et {aside, spell} {aside, plural, one {est écarté} other {sont écartés}}.} other {, {aside, spell} {aside, plural, one {est écarté} other {sont écartés}} et {unused, spell} {unused, plural, one {n'est pas utilisé} other {ne sont pas utilisés}}.}} `` |
| draft | `dash.register_ungraded` | `` {n, spell, cap} {n, plural, one {test} other {tests}} registered: {aside, spell} set aside, and none used as evidence yet because the channels aren't graded. `` | `` {n, spell, cap} {n, plural, one {test enregistré} other {tests enregistrés}} : {aside, spell} {aside, plural, one {écarté} other {écartés}}, et aucun ne sert encore de preuve, car les canaux n'ont pas de niveau. `` |
| draft | `dash.weeks_apart` | `` {models} {n, plural, one {was} other {were}} fitted with {weeks, spell} more {weeks, plural, one {week} other {weeks}} left out ({places}{notes, select, true {; see the data note} other {}}), so {n, plural, one {its} other {their}} results aren't compared line by line with the other models. `` | `` {models} {n, plural, one {a été ajusté} other {ont été ajustés}} en excluant {weeks, plural, one {une semaine} other {{weeks, spell} semaines}} de plus ({places}{notes, select, true { ; voir la note sur les données} other {}}) : {n, plural, one {ses} other {leurs}} résultats ne sont donc pas comparés ligne à ligne aux autres modèles. `` |
| draft | `dash.data_apart` | `` The models were fitted on different data, so their results aren't compared line by line{notes, select, true {. The data note above says what differs} other {}}. Each model's own numbers stand. `` | `` Les modèles ont été ajustés sur des données différentes : leurs résultats ne sont donc pas comparés ligne à ligne{notes, select, true {. La note sur les données ci-dessus indique ce qui diffère} other {}}. Les chiffres propres à chaque modèle restent valables. `` |
| draft | `dash.shown_as_count` | `` {models} {n, plural, one {was exported as revenue, but its} other {were exported as revenue, but their}} outcome column, {column}, looks like a count, so this page shows it as a count. ``<br>column: the outcome's column in the data file, such as orders | `` {models} {n, plural, one {a été exporté comme chiffre d'affaires, mais sa} other {ont été exportés comme chiffre d'affaires, mais leur}} colonne de résultat, {column}, ressemble à une quantité : cette page la présente donc comme telle. `` |
| draft | `dash.synthetic` | `` Synthetic business: the true returns are known. The case study shows where these models are wrong. `` | `` Entreprise synthétique : les vrais rendements sont connus. L'étude de cas montre où ces modèles se trompent. `` |
| draft | `dash.they.agree` | `` they agree on {names} ``<br>after a clause that named the models | `` ils s'accordent sur {names} `` |
| draft | `dash.they.disagree` | `` they diverge on {names} ``<br>after a clause that named the models | `` ils divergent sur {names} `` |
| draft | `dash.they.advice` | `` they give opposite budget advice on {names} ``<br>after a clause that named the models | `` ils donnent des conseils budgétaires opposés sur {names} `` |
| draft | `dash.advice` | `` the models give opposite budget advice on {names} `` | `` les modèles donnent des conseils budgétaires opposés sur {names} `` |
| draft | `dash.nothing_common` | `` the models have no channels in common `` | `` les modèles n'ont aucun canal en commun `` |
| draft | `dash.overview` | `` {model}: {spend} of media drove {change} {count, select, true {} other {of }}incremental {outcome}, {roi} per unit of spend{given, select, models { (range {lo} to {hi} across {n} models)} interval { ({level} interval {lo} to {hi})} other {}}. `` | `` {model} : {spend} de médias ont généré {change} d'effet incrémental ({outcome}), soit {roi} par unité dépensée{given, select, models { (de {lo} à {hi} sur {n} modèles)} interval { (intervalle à {level} : {lo} à {hi})} other {}}. `` |
| draft | `dash.lacks` | `` {model} doesn't include {names} ({spend} of spend), so its totals can't be set beside the other {n, plural, one {model's} other {models'}}. ``<br>names: channels; spend: what the other models spend on them; n: the other models | `` {model} n'inclut pas {names} ({spend} de dépenses) : ses totaux ne se comparent donc pas à ceux {n, plural, one {de l'autre modèle} other {des autres modèles}}. `` |
| draft | `dash.lacks_some` | `` {model} doesn't include {names} ({spend} of spend), so its totals can't be set beside those of a model that does. ``<br>when another model lacks a channel too; n: the channels in names, for a language whose verb or pronoun depends on it | `` {model} n'inclut pas {names} ({spend} de dépenses) : ses totaux ne se comparent donc pas à ceux d'un modèle qui {n, plural, one {l'} other {les }}inclut. `` |
| draft | `dash.limit_missing` | `` {n, plural, one {The limit for {names} uses its grade from the models that include it.} other {The limits for {names} use their grades from the models that include them.}} ``<br>after the limits, for channels some model lacks | `` {n, plural, one {La limite de {names} suit son niveau de preuve chez les modèles qui l'incluent.} other {Les limites de {names} suivent leurs niveaux de preuve chez les modèles qui les incluent.}} `` |
| draft | `dash.top_same` | `` {name} has the highest ROI in {part, select, true {{models}} other {{n, plural, =1 {the model} =2 {both models} other {every model}}}} `` | `` {name} a le ROI le plus élevé dans {part, select, true {{models}} other {{n, plural, =1 {le modèle} =2 {les deux modèles} other {tous les modèles}}}} `` |
| draft | `dash.top_none` | `` no channel's ROI is above zero in {part, select, true {{models}} other {{n, plural, =1 {the model} =2 {either model} other {any model}}}} `` | `` aucun canal n'a un ROI supérieur à zéro{part, select, true { dans {models}} other {{n, plural, =1 { dans le modèle} other {, quel que soit le modèle}}}} `` |
| draft | `dash.top_apart` | `` The models disagree on the best channel: {list} `` | `` Les modèles ne désignent pas le même meilleur canal : {list} `` |
| draft | `dash.top_says` | `` {model} says {name} `` | `` {name} selon {model} `` |
| draft | `dash.in_model` | `` {names} in {model} `` | `` {names} dans {model} `` |
| draft | `dash.mroi.below` | `` Marginal ROI below 1 means the next unit of spend returns less than it costs: {list}. `` | `` Un ROI marginal inférieur à 1 signifie que la prochaine unité dépensée rapporte moins qu'elle ne coûte : {list}. `` |
| draft | `dash.mroi.unknown` | `` No model gives a marginal ROI, so whether the next unit of spend pays back isn't known. `` | `` Aucun modèle ne donne de ROI marginal : on ne sait donc pas si la prochaine unité dépensée est rentable. `` |
| draft | `dash.mroi.where_estimated` | `` Where a marginal ROI was estimated, the next unit of spend still returns more than it costs. `` | `` Là où un ROI marginal a été estimé, la prochaine unité dépensée rapporte encore plus qu'elle ne coûte. `` |
| draft | `dash.mroi.all` | `` Every channel's next unit of spend still returns more than it costs. `` | `` Pour tous les canaux, la prochaine unité dépensée rapporte encore plus qu'elle ne coûte. `` |
| draft | `dash.mroi.count` | `` {some, select, true {In {models}, the} other {The}} outcome is a count, so ROI here is a number per unit of spend. {n, plural, one {The model doesn't know what the outcome is worth, so it can't} other {The models don't know what the outcome is worth, so they can't}} say whether spend pays back. ``<br>a count: orders, sign-ups; what the outcome is worth: what one order brings in; some: other models on the page explain money, and a sentence on their marginal ROI comes first | `` {some, select, true {Dans {models}, le} other {Le}} résultat est une quantité : le ROI est donc ici un nombre par unité dépensée. {n, plural, one {Le modèle ne sait pas ce que vaut une unité de ce résultat : il ne peut donc pas} other {Les modèles ne savent pas ce que vaut une unité de ce résultat : ils ne peuvent donc pas}} dire si une dépense est rentable. `` |
| draft | `dash.mroi.missing` | `` No marginal ROI for {list}. `` | `` Pas de ROI marginal pour {list}. `` |
| draft | `dash.contribution` | `` {named, select, true {In {model}, baseline} other {Baseline}} is {share} of {outcome}; {name} is the largest media contributor at {top}{synergy, select, true {, and synergy adds {extra}} other {}}. `` | `` {named, select, true {Dans {model}, le niveau de base} other {Le niveau de base}} représente {share} du total ({outcome}) ; {name} est la plus grosse contribution média avec {top}{synergy, select, true {, et la synergie ajoute {extra}} other {}}. `` |
| draft | `dash.no_contribution` | `` No channel adds to {outcome} in {named, select, true {{model}} other {the model}}. `` | `` Aucun canal ne contribue au total ({outcome}) dans {named, select, true {{model}} other {le modèle}}. `` |
| draft | `dash.saturation` | `` In {model}, {name} is closest to saturation: its next unit of spend returns {mroi}, against {roi} on average. `` | `` Dans {model}, {name} est le canal le plus proche de la saturation : sa prochaine unité dépensée rapporte {mroi}, contre {roi} en moyenne. `` |
| draft | `dash.s_shaped` | `` {names}'s curve {n, plural, one {is} other {are}} S-shaped: returns on extra spend rise before they fall, so marginal ROI isn't lowest at the top. `` | `` {names} : courbe en S. Le rendement des dépenses supplémentaires monte avant de baisser : le ROI marginal n'est donc pas le plus bas en haut de la courbe. `` |
| draft | `dash.optimizer` | `` {limit, select, grade {Within each channel's grade limit} none {With no limit per channel} other {Within ±{pct} per channel}}, {model} would move about {moved} out of {out_of} and most into {into}, for an expected {gains, select, true {gain} other {change}} of {change}{how_sure, select, true { ({gain})} other {}}. `` | `` {limit, select, grade {Dans la limite du niveau de chaque canal} none {Sans limite par canal} other {À ±{pct} par canal}}, {model} déplacerait environ {moved} en les prenant surtout à {out_of} et en les donnant surtout à {into}, pour {gains, select, true {un gain attendu} other {une variation attendue}} de {change}{how_sure, select, true { ({gain})} other {}}. `` |
| draft | `dash.optimizer_unspent` | `` {limit, select, grade {Within each channel's grade limit} none {With no limit per channel} other {Within ±{pct} per channel}}, {model} would raise no channel and leave {unspent} unspent, for an expected {gains, select, true {gain} other {change}} of {change}{how_sure, select, true { ({gain})} other {}}. `` | `` {limit, select, grade {Dans la limite du niveau de chaque canal} none {Sans limite par canal} other {À ±{pct} par canal}}, {model} n'augmenterait aucun canal et laisserait {unspent} non dépensés, pour {gains, select, true {un gain attendu} other {une variation attendue}} de {change}{how_sure, select, true { ({gain})} other {}}. `` |
| draft | `dash.cautious_same` | `` The cautious plan is the same. `` | `` Le plan prudent est identique. `` |
| draft | `dash.cautious` | `` The cautious plan gives up {given_up} of expected gain to raise the 10th-percentile outcome by {raised}{how_sure, select, true { ({gain})} other {}}. `` | `` Le plan prudent renonce à {given_up} de gain attendu pour relever de {raised} le résultat au 10e centile{how_sure, select, true { ({gain})} other {}}. `` |
| draft | `dash.health` | `` {model} is {verdict, select, healthy {healthy} usable {usable with caution} not {not reliable} other {unknown}}{n, plural, =0 {} one { with # warning} other { with # warnings}}{held, select, true {; on held-out weeks R² is {r2} and the average error {mape}} other {}}. `` | `` {model} : {verdict, select, healthy {fiable} usable {utilisable avec prudence} not {non fiable} other {fiabilité inconnue}}{n, plural, =0 {} one {, avec # avertissement} other {, avec # avertissements}}{held, select, true { ; sur les semaines mises de côté, R² de {r2} et erreur moyenne de {mape}} other {}}. `` |
| draft | `dash.scenario` | `` Move the sliders to try a budget; the change is against current spend, computed on every posterior draw{robyn, select, true { (for Robyn, on each of its Pareto-optimal models)} other {}}. `` | `` Déplacez les curseurs pour essayer un budget ; la variation est mesurée par rapport aux dépenses actuelles, calculée sur chaque tirage a posteriori{robyn, select, true { (pour Robyn, sur chacun de ses modèles Pareto-optimaux)} other {}}. `` |
| draft | `page.title` | `` Rapid MMM dashboard ``<br>MMM is marketing mix modelling | `` Tableau de bord Rapid MMM `` |
| draft | `page.skip` | `` Skip to content `` | `` Aller au contenu `` |
| draft | `page.sections` | `` Dashboard sections `` | `` Sections du tableau de bord `` |
| draft | `page.no_charts` | `` This browser couldn't draw the charts, so they are hidden. Every number is still in the tables below each section. `` | `` Ce navigateur n'a pas pu afficher les graphiques : ils sont masqués. Tous les chiffres restent dans les tableaux sous chaque section. `` |
| draft | `page.credit` | `` Created by {name} `` | `` Créé par {name} `` |
| draft | `page.footer` | `` Built with {generator} from the same results code as the MCP tools. Charts: Chart.js. No data leaves this page. `` | `` Généré avec {generator}, à partir du même code de résultats que les outils MCP. Graphiques : Chart.js. Aucune donnée ne quitte cette page. `` |
| draft | `page.language` | `` Language `` | `` Langue `` |
| draft | `page.dataset` | `` Dataset `` | `` Jeu de données `` |
| draft | `page.geo` | `` Geo `` | `` Zone `` |
| draft | `page.all_geos` | `` National (all geos) `` | `` National (toutes les zones) `` |
| draft | `page.theme.auto` | `` Auto `` | `` Auto `` |
| draft | `page.theme.light` | `` Light `` | `` Clair `` |
| draft | `page.theme.dark` | `` Dark `` | `` Sombre `` |
| draft | `page.theme.button` | `` Colour theme: {theme, select, auto {follow system} light {light} other {dark}}. Click to change. `` | `` Thème de couleur : {theme, select, auto {selon le système} light {clair} other {sombre}}. Cliquer pour changer. `` |
| draft | `page.subtitle.none` | `` No model passes the health checks, so no results are shown `` | `` Aucun modèle ne passe les contrôles de fiabilité : aucun résultat n'est affiché `` |
| draft | `page.subtitle.models` | `` {n, plural, =1 {Model: {names}} other {# models: {names}}} `` | `` {n, plural, =1 {Modèle : {names}} other {# modèles : {names}}} `` |
| draft | `page.subtitle.geo` | `` geo: {geo} `` | `` zone : {geo} `` |
| draft | `page.named` | `` {name}: {text} `` | `` {name} : {text} `` |
| draft | `page.colon` | `` {text}: `` | `` {text} : `` |
| draft | `page.brackets` | `` {text} ({more}) `` | `` {text} ({more}) `` |
| draft | `page.range` | `` {low} to {high} `` | `` {low} à {high} `` |
| draft | `page.k_of_n` | `` {count} of {of} models `` | `` {count} modèles sur {of} `` |
| draft | `page.none` | `` none `` | `` aucun `` |
| draft | `page.yes` | `` yes `` | `` oui `` |
| draft | `page.model` | `` Model `` | `` Modèle `` |
| draft | `page.show_table` | `` Show the numbers as a table `` | `` Afficher les chiffres en tableau `` |
| draft | `page.holdout_flag` | `` holdout not clean `` | `` semaines de test non étanches `` |
| draft | `page.holdout_leaks` | `` Not a clean holdout: the engine leaks the held-out weeks into the fit. `` | `` Test non étanche : le moteur laisse filtrer les semaines mises de côté dans l'ajustement. `` |
| draft | `page.roi_grade` | `` ROI {grade} ``<br>grade is grade A or not graded | `` ROI {grade} `` |
| draft | `page.curve_grade` | `` curve {grade} ``<br>grade is grade A or not graded | `` courbe {grade} `` |
| draft | `page.level_interval` | `` {level} interval `` | `` intervalle à {level} `` |
| draft | `page.range_across` | `` range across {n} models `` | `` étendue sur {n} modèles `` |
| draft | `page.interval_is` | `` interval {range} `` | `` intervalle {range} `` |
| draft | `page.bands_draws` | `` {level} intervals across posterior draws `` | `` les intervalles à {level} sur les tirages a posteriori `` |
| draft | `page.bands_models` | `` {named, select, true {for {models}, } other {}}the range across its Pareto-optimal models (model-selection spread, not a posterior) `` | `` {named, select, true {pour {models}, } other {}}l'étendue sur ses modèles Pareto-optimaux (écart de sélection de modèles, et non une loi a posteriori) `` |
| draft | `page.interval` | `` interval `` | `` intervalle `` |
| draft | `page.estimate` | `` estimate `` | `` estimation `` |
| draft | `page.change` | `` change `` | `` variation `` |
| draft | `page.no_change` | `` no change `` | `` aucun changement `` |
| draft | `page.baseline` | `` Baseline `` | `` Niveau de base `` |
| draft | `page.synergy` | `` Synergy `` | `` Synergie `` |
| draft | `page.synergy_of` | `` Synergy: {names} `` | `` Synergie : {names} `` |
| draft | `page.incremental` | `` Incremental {outcome} `` | `` Effet incrémental ({outcome}) `` |
| draft | `page.break_even` | `` break-even ({value}) `` | `` seuil ({value}) `` |
| draft | `page.weeks` | `` {n} weeks `` | `` {n} semaines `` |
| draft | `page.p_gain` | `` P(gain) ``<br>the probability of a gain | `` P(gain) `` |
| draft | `page.models_gain` | `` Models with a gain `` | `` Modèles avec un gain `` |
| draft | `page.verdict.healthy` | `` Healthy `` | `` Fiable `` |
| draft | `page.verdict.caution` | `` Usable with caution `` | `` Utilisable avec prudence `` |
| draft | `page.verdict.unreliable` | `` Not reliable `` | `` Non fiable `` |
| draft | `page.verdict.unknown` | `` Unknown `` | `` Inconnu `` |
| draft | `page.agree.agree` | `` agree `` | `` d'accord `` |
| draft | `page.agree.disagree` | `` disagree `` | `` en désaccord `` |
| draft | `page.agree.inconclusive` | `` inconclusive `` | `` non concluant `` |
| draft | `page.agree.conflict` | `` conflict `` | `` conflit `` |
| draft | `page.agree.partly_agree` | `` partly agree `` | `` en partie d'accord `` |
| draft | `page.status.pass` | `` pass `` | `` OK `` |
| draft | `page.status.review` | `` review `` | `` à revoir `` |
| draft | `page.status.fail` | `` fail `` | `` échec `` |
| draft | `page.shape.circle` | `` circle `` | `` cercle `` |
| draft | `page.shape.diamond` | `` diamond `` | `` losange `` |
| draft | `page.shape.triangle` | `` triangle `` | `` triangle `` |
| draft | `page.shape.square` | `` square `` | `` carré `` |
| draft | `page.split.all` | `` all ``<br>which weeks a fit figure covers | `` toutes `` |
| draft | `page.split.train` | `` train ``<br>the weeks the model was fitted on | `` ajustement `` |
| draft | `page.split.test` | `` test ``<br>the weeks held out of the fit | `` test `` |
| draft | `page.level.national` | `` national `` | `` national `` |
| draft | `page.level.geo` | `` geo `` | `` zone `` |
| draft | `page.direction.increase` | `` increase `` | `` augmenter `` |
| draft | `page.direction.decrease` | `` decrease `` | `` réduire `` |
| draft | `page.direction.hold` | `` hold `` | `` maintenir `` |
| draft | `page.method.last_click` | `` Last click ``<br>a way of crediting conversions to channels | `` Dernier clic `` |
| draft | `page.method.linear` | `` Linear ``<br>a way of crediting conversions to channels | `` Linéaire `` |
| draft | `page.tab.overview` | `` Overview `` | `` Vue d'ensemble `` |
| draft | `page.tab.channels` | `` Channels `` | `` Canaux `` |
| draft | `page.tab.curves` | `` Response curves `` | `` Courbes de réponse `` |
| draft | `page.tab.scenario` | `` Scenario planner `` | `` Simulateur de budget `` |
| draft | `page.tab.optimiser` | `` Optimiser `` | `` Optimiseur `` |
| draft | `page.tab.creatives` | `` Creative effectiveness `` | `` Efficacité des créations `` |
| draft | `page.tab.compare` | `` Model comparison `` | `` Comparaison des modèles `` |
| draft | `page.tab.evidence` | `` Other evidence `` | `` Autres éléments `` |
| draft | `page.tab.grades` | `` Evidence grades `` | `` Niveaux de preuve `` |
| draft | `page.tab.experiments` | `` Experiments `` | `` Tests `` |
| draft | `page.tab.health` | `` Model health `` | `` Fiabilité des modèles `` |
| draft | `page.col.creative` | `` Creative `` | `` Création `` |
| draft | `page.col.channel` | `` Channel `` | `` Canal `` |
| draft | `page.col.spend` | `` Spend `` | `` Dépenses `` |
| draft | `page.col.roi` | `` ROI `` | `` ROI `` |
| draft | `page.col.mroi` | `` mROI ``<br>marginal return on investment | `` mROI `` |
| draft | `page.col.relative_effect` | `` Relative effect `` | `` Effet relatif `` |
| draft | `page.col.interval` | `` Interval `` | `` Intervalle `` |
| draft | `page.col.p_above_average` | `` P(above channel average) `` | `` P(au-dessus de la moyenne du canal) `` |
| draft | `page.col.reading` | `` Reading `` | `` Lecture `` |
| draft | `page.col.attribute` | `` Attribute `` | `` Attribut `` |
| draft | `page.col.level` | `` Level vs reference `` | `` Modalité vs référence `` |
| draft | `page.col.effect` | `` Effect `` | `` Effet `` |
| draft | `page.col.p_effect` | `` P(effect > 1) `` | `` P(effet > 1) `` |
| draft | `page.col.roi_interval` | `` ROI interval `` | `` Intervalle du ROI `` |
| draft | `page.col.mroi_interval` | `` mROI interval `` | `` Intervalle du mROI `` |
| draft | `page.col.p_roi` | `` P(ROI > 1) or models `` | `` P(ROI > 1) ou modèles `` |
| draft | `page.col.evidence` | `` Evidence `` | `` Preuves `` |
| draft | `page.col.pair` | `` Pair `` | `` Paire `` |
| draft | `page.col.extra_outcome` | `` Extra outcome at current spend `` | `` Résultat supplémentaire aux dépenses actuelles `` |
| draft | `page.col.p_synergy` | `` P(synergy > 0) `` | `` P(synergie > 0) `` |
| draft | `page.col.source` | `` Source `` | `` Source `` |
| draft | `page.col.outcome` | `` Outcome `` | `` Résultat `` |
| draft | `page.col.share` | `` Share of total `` | `` Part du total `` |
| draft | `page.col.share_interval` | `` Share interval `` | `` Intervalle de la part `` |
| draft | `page.col.question` | `` Question `` | `` Question `` |
| draft | `page.col.answer` | `` Answer `` | `` Réponse `` |
| draft | `page.col.fix` | `` Fix `` | `` Action `` |
| draft | `page.col.test` | `` Test `` | `` Test `` |
| draft | `page.col.region` | `` Region `` | `` Région `` |
| draft | `page.col.start` | `` Start `` | `` Début `` |
| draft | `page.col.lift` | `` Lift `` | `` Effet `` |
| draft | `page.col.lift_revenue` | `` Lift in revenue (90% range) `` | `` Effet sur le chiffre d'affaires (intervalle à 90 %) `` |
| draft | `page.col.lift_outcome` | `` Lift in outcome (90% range) ``<br>when a test on the page measured a count, such as orders | `` Effet sur le résultat (intervalle à 90 %) `` |
| draft | `page.col.status` | `` Status `` | `` Statut `` |
| draft | `page.col.why` | `` Why `` | `` Pourquoi `` |
| draft | `page.col.calibrates` | `` Calibrates ``<br>the models a test calibrates | `` Calibre `` |
| draft | `page.col.current_spend` | `` Current spend `` | `` Dépenses actuelles `` |
| draft | `page.col.scenario_spend` | `` Scenario spend `` | `` Dépenses du scénario `` |
| draft | `page.col.outcome_change` | `` Change in outcome `` | `` Variation du résultat `` |
| draft | `page.col.current` | `` Current `` | `` Actuel `` |
| draft | `page.col.recommended` | `` Recommended `` | `` Recommandé `` |
| draft | `page.col.change` | `` Change `` | `` Variation `` |
| draft | `page.col.outcome_effect` | `` Outcome change `` | `` Effet sur le résultat `` |
| draft | `page.col.verdict` | `` Verdict `` | `` Verdict `` |
| draft | `page.col.overlap` | `` Overlap `` | `` Recoupement `` |
| draft | `page.col.split_model` | `` Split · model `` | `` Période · modèle `` |
| draft | `page.col.r2` | `` R² `` | `` R² `` |
| draft | `page.col.mape` | `` MAPE `` | `` MAPE `` |
| draft | `page.col.wmape` | `` wMAPE `` | `` wMAPE `` |
| draft | `page.col.forecast` | `` Forecast `` | `` Prévision `` |
| draft | `page.col.holdout_mape` | `` Holdout MAPE `` | `` MAPE hors échantillon `` |
| draft | `page.col.holdout_r2` | `` Holdout R² `` | `` R² hors échantillon `` |
| draft | `page.col.no_media` | `` Against no media `` | `` Par rapport à sans médias `` |
| draft | `page.col.mape_change` | `` MAPE change `` | `` Variation de la MAPE `` |
| draft | `page.col.week` | `` Week `` | `` Semaine `` |
| draft | `page.col.actual` | `` Actual `` | `` Réel `` |
| draft | `page.col.method` | `` Method `` | `` Méthode `` |
| draft | `page.col.mta_roas` | `` MTA ROAS `` | `` ROAS MTA `` |
| draft | `page.col.mta_conversions` | `` MTA conversions per unit of spend ``<br>in place of MTA ROAS for a model whose outcome is a count | `` Conversions MTA par unité dépensée `` |
| draft | `page.col.check` | `` Check `` | `` Contrôle `` |
| draft | `page.col.message` | `` Message `` | `` Message `` |
| draft | `page.col.fit` | `` Fit `` | `` Ajustement `` |
| draft | `page.axis.roi` | `` Incremental outcome per unit of spend `` | `` Résultat incrémental par unité dépensée `` |
| draft | `page.axis.mroi` | `` Return on the next unit of spend `` | `` Rendement de la prochaine unité dépensée `` |
| draft | `page.creatives.lede` | `` Each creative's effect per unit of spend against its channel's average creative (1 = the channel's spend-weighted average). Points are estimates, bars are {bands}.{geo, select, true { Creative effects are estimated nationally; they are the same in every geo.} other {}} `` | `` Effet de chaque création par unité dépensée, par rapport à la création moyenne de son canal (1 = moyenne du canal pondérée par les dépenses). Les points sont les estimations ; les barres, {bands}.{geo, select, true { Les effets des créations sont estimés au niveau national ; ils sont les mêmes dans toutes les zones.} other {}} `` |
| draft | `page.creatives.better` | `` {names} {n, plural, one {beats} other {beat}} its channel's average creative `` | `` Au-dessus de la création moyenne de leur canal : {names} `` |
| draft | `page.creatives.none` | `` No creative clearly beats its channel's average `` | `` Aucune création ne dépasse nettement la moyenne de son canal `` |
| draft | `page.creatives.worse` | `` {names} {n, plural, one {falls} other {fall}} short of it ``<br>it is the channel's average creative, from the clause before | `` en dessous : {names} `` |
| draft | `page.creatives.flagged` | `` {names} {n, plural, one {is} other {are}} flagged: too little spend or variation to estimate on {n, plural, one {its} other {their}} own. `` | `` Signalé : {names}. Trop peu de dépenses ou de variation pour une estimation séparée. `` |
| draft | `page.creatives.card` | `` Creatives against their channel `` | `` Les créations face à leur canal `` |
| draft | `page.creatives.chart` | `` Relative effect of each creative. {line} `` | `` Effet relatif de chaque création. {line} `` |
| draft | `page.creatives.axis` | `` Effect per unit of spend vs the channel's average creative `` | `` Effet par unité dépensée vs la création moyenne du canal `` |
| draft | `page.creatives.average` | `` channel average (1.0) `` | `` moyenne du canal (1,0) `` |
| draft | `page.creatives.tip` | `` {value} (interval {interval}){flagged, select, true {, flagged} other {}} `` | `` {value} (intervalle {interval}){flagged, select, true {, signalé} other {}} `` |
| draft | `page.attributes.card` | `` What creative attributes do `` | `` Ce que font les attributs des créations `` |
| draft | `page.attributes.effect` | `` {name} {lifts, select, true {lifts} other {cuts}} effectiveness by about {by} `` | `` {name} {lifts, select, true {augmente} other {réduit}} l'efficacité d'environ {by} `` |
| draft | `page.attributes.none` | `` No attribute's effect is clearly different from its reference level. `` | `` Aucun attribut n'a un effet nettement différent de sa modalité de référence. `` |
| draft | `page.attributes.chart` | `` Attribute effects. {line} `` | `` Effets des attributs. {line} `` |
| draft | `page.attributes.note` | `` An attribute effect multiplies effectiveness against the reference level, compared within channels. `` | `` L'effet d'un attribut multiplie l'efficacité par rapport à la modalité de référence, au sein des canaux. `` |
| draft | `page.attributes.axis` | `` Effect against the reference level `` | `` Effet par rapport à la modalité de référence `` |
| draft | `page.attributes.no_effect` | `` no effect (1.0) `` | `` aucun effet (1,0) `` |
| draft | `page.left_out` | `` Left out `` | `` Exclus `` |
| draft | `page.case_study` | `` Read the case study `` | `` Lire l'étude de cas `` |
| draft | `page.data_notes` | `` {n, plural, one {Data note} other {Data notes}} `` | `` {n, plural, one {Note sur les données} other {Notes sur les données}} `` |
| draft | `page.not_compared` | `` Not compared `` | `` Non comparé `` |
| draft | `page.overview.lede` | `` {n, plural, =1 {One model.} other {# models fitted to the same business.}} Intervals are {bands}. `` | `` {n, plural, =1 {Un modèle.} other {# modèles ajustés sur la même entreprise.}} Les intervalles sont {bands}. `` |
| draft | `page.overview.default` | `` default ``<br>in brackets after the model the page opens on | `` par défaut `` |
| draft | `page.overview.engine` | `` Engine ``<br>the modelling software | `` Moteur `` |
| draft | `page.overview.not_stated` | `` not stated `` | `` non précisé `` |
| draft | `page.overview.period` | `` Period `` | `` Période `` |
| draft | `page.overview.outcome` | `` Outcome `` | `` Résultat `` |
| draft | `page.overview.health` | `` Health `` | `` Fiabilité `` |
| draft | `page.overview.models` | `` Models `` | `` Modèles `` |
| draft | `page.overview.draws` | `` Draws ``<br>posterior draws | `` Tirages `` |
| draft | `page.overview.pareto` | `` {n} Pareto-optimal (model-selection spread, not a posterior) `` | `` {n} Pareto-optimaux (écart de sélection de modèles, et non une loi a posteriori) `` |
| draft | `page.overview.spend` | `` Total media spend `` | `` Total des dépenses média `` |
| draft | `page.synergy.note` | `` {pair}: {lift} {estimated, select, true {(estimated by the model{has_interval, select, true {, interval {interval}} other {}}{has_share, select, true {; P(synergy > 0) {share}} other {}})} other {(supplied in interactions.csv, not estimated by the model)}}. `` | `` {pair} : {lift} {estimated, select, true {(estimé par le modèle{has_interval, select, true {, intervalle {interval}} other {}}{has_share, select, true { ; P(synergie > 0) {share}} other {}})} other {(fourni dans interactions.csv, non estimé par le modèle)}}. `` |
| draft | `page.synergy.included` | `` Included in the incremental outcome above. `` | `` Inclus dans le résultat incrémental ci-dessus. `` |
| draft | `page.channels.lede` | `` ROI is switch-off ROI: the outcome lost if the channel were switched off for the whole period, per unit of its spend, including any synergy it's part of, so it means the same for every engine. Marginal ROI (mROI) is the return on the next unit. Points are estimates, bars are {bands}. Contributions below count each synergy once, on its own line, so they add up to the total. `` | `` Le ROI est un ROI d'arrêt : le résultat perdu si le canal était coupé pendant toute la période, par unité dépensée, y compris les synergies auxquelles il participe ; il a donc le même sens pour tous les moteurs. Le ROI marginal (mROI) est le rendement de la prochaine unité. Les points sont les estimations ; les barres, {bands}. Les contributions ci-dessous comptent chaque synergie une seule fois, sur sa propre ligne : leur somme est donc égale au total. `` |
| draft | `page.channels.roi` | `` Return on investment `` | `` Retour sur investissement `` |
| draft | `page.channels.roi_chart` | `` ROI per channel and model: {line} `` | `` ROI par canal et par modèle : {line} `` |
| draft | `page.channels.mroi` | `` Marginal return `` | `` Rendement marginal `` |
| draft | `page.channels.mroi_chart` | `` Marginal ROI per channel and model: {line} `` | `` ROI marginal par canal et par modèle : {line} `` |
| draft | `page.channels.graded` | `` Each channel's label carries its evidence grade, A (strongest) to D: the ROI grade beside ROI, the curve grade beside marginal ROI and the curves. The table says what would raise it. `` | `` L'étiquette de chaque canal porte son niveau de preuve, de A (le plus solide) à D : le niveau du ROI à côté du ROI, le niveau de la courbe à côté du ROI marginal et des courbes. Le tableau indique ce qui le relèverait. `` |
| draft | `page.channels.not_graded` | `` Not graded: this page was built without a grades file, so no channel's evidence is graded. `` | `` Sans niveau : cette page a été générée sans fichier de niveaux, aucun canal n'a donc de niveau de preuve. `` |
| draft | `page.synergy.card` | `` Synergy between channels `` | `` Synergie entre canaux `` |
| draft | `page.synergy.estimated` | `` estimated by the model `` | `` estimé par le modèle `` |
| draft | `page.synergy.supplied` | `` supplied (interactions.csv) `` | `` fourni (interactions.csv) `` |
| draft | `page.synergy.add` | `` {how, select, supplied {{names} add {lift} together, a figure supplied with the model, not estimated by it.} clear {{names} add {lift} together, and the interval is above zero.} other {{names} add an estimated {lift} together, but the interval ({interval}) includes zero: P(synergy > 0) is {share}, so don't plan on it.}} `` | `` {how, select, supplied {{names} ajoutent {lift} ensemble, un chiffre fourni avec le modèle et non estimé par lui.} clear {{names} ajoutent {lift} ensemble, et l'intervalle est au-dessus de zéro.} other {{names} ajoutent ensemble {lift} selon l'estimation, mais l'intervalle ({interval}) contient zéro : P(synergie > 0) est de {share}, ne comptez donc pas dessus.}} `` |
| draft | `page.synergy.how` | `` Synergy is only estimated for the pairs declared in the fit config, with a prior centred on zero. Its uncertainty is carried draw by draw into the scenario planner and optimiser. `` | `` La synergie n'est estimée que pour les paires déclarées dans la configuration, avec un a priori centré sur zéro. Son incertitude est reportée tirage par tirage dans le simulateur de budget et l'optimiseur. `` |
| draft | `page.contribution.card` | `` Where the outcome comes from `` | `` D'où vient le résultat `` |
| draft | `page.contribution.chart` | `` Share of total outcome by source. {lines} `` | `` Part du résultat total par source. {lines} `` |
| draft | `page.contribution.not_in_model` | `` {name}: not in this model ``<br>name: a channel | `` {name} : pas dans ce modèle `` |
| draft | `page.calibration.card` | `` Calibration with experiments `` | `` Calibration par des tests `` |
| draft | `page.calibration.line` | `` Channels calibrated with a lift test — {list}. `` | `` Canaux calibrés avec un test : {list}. `` |
| draft | `page.calibration.calibrated` | `` calibrated `` | `` calibré `` |
| draft | `page.calibration.refused` | `` refused `` | `` refusé `` |
| draft | `page.calibration.where` | `` {name} in {model} `` | `` {name} dans {model} `` |
| draft | `page.calibration.set_aside` | `` {test} was set aside. {reason} `` | `` {test} : écarté. {reason} `` |
| draft | `page.calibration.aside_title` | `` Tests set aside `` | `` Tests écartés `` |
| draft | `page.calibration.note` | `` A calibrated channel's ROI is anchored to a real experiment, so it deserves more weight than an uncalibrated one. `` | `` Le ROI d'un canal calibré s'appuie sur un test réel : il mérite donc plus de poids que celui d'un canal non calibré. `` |
| draft | `page.grades.lede` | `` Each grade answers four questions, and the weakest answer sets it: A Confident, B Likely, C Unclear, D Unreliable. `` | `` Chaque niveau répond à quatre questions, et la réponse la plus faible le fixe : A Solide, B Probable, C Incertain, D Non fiable. `` |
| draft | `page.grades.found` | `` What we found `` | `` Ce que nous avons constaté `` |
| draft | `page.register.title` | `` Experiments register `` | `` Registre des tests `` |
| draft | `page.register.lede` | `` A test set aside stays on record but never moves a model. `` | `` Un test écarté reste enregistré, mais n'influence jamais un modèle. `` |
| draft | `page.register.used` | `` used `` | `` utilisé `` |
| draft | `page.register.not_graded` | `` not graded `` | `` sans niveau `` |
| draft | `page.register.not_used` | `` not used `` | `` non utilisé `` |
| draft | `page.register.set_aside` | `` set aside `` | `` écarté `` |
| draft | `page.register.no_model` | `` no model on this page `` | `` aucun modèle de cette page `` |
| draft | `page.curves.lede` | `` Incremental outcome at each spend level, drawn as a smooth monotone curve through the exported points. The line is the estimate, the shaded band {bands}, and the marker today's spend. `` | `` Résultat incrémental à chaque niveau de dépenses, tracé comme une courbe monotone lisse passant par les points exportés. La ligne est l'estimation ; la bande ombrée, {bands} ; le repère, les dépenses actuelles. `` |
| draft | `page.curves.line` | `` {name}: {spend} today returns {outcome}; the next unit returns {mroi}. `` | `` {name} : {spend} aujourd'hui rapportent {outcome} ; la prochaine unité rapporte {mroi}. `` |
| draft | `page.curves.raise` | `` Curve {grade}; {raise}. `` | `` Courbe {grade} ; {raise}. `` |
| draft | `page.curves.limits` | `` Curve {grade}, {set_by}; {also}. `` | `` Courbe {grade}, {set_by} ; {also}. `` |
| draft | `page.curves.chart` | `` Response curve for {name} in {model}. {line} `` | `` Courbe de réponse de {name} dans {model}. {line} `` |
| draft | `page.curves.current` | `` current spend `` | `` dépenses actuelles `` |
| draft | `page.scenario.spend` | `` Spend per channel `` | `` Dépenses par canal `` |
| draft | `page.scenario.reset` | `` Reset to current spend `` | `` Revenir aux dépenses actuelles `` |
| draft | `page.scenario.result` | `` Result `` | `` Résultat `` |
| draft | `page.scenario.by_channel` | `` Change by channel `` | `` Variation par canal `` |
| draft | `page.scenario.chart` | `` Change in incremental outcome by channel for the chosen budget `` | `` Variation du résultat incrémental par canal pour le budget choisi `` |
| draft | `page.scenario.note` | `` Interpolated from the exported response curves; spend beyond a curve's last point is treated as fully saturated. Synergy between channels is included and scales with each channel's response. `` | `` Interpolé à partir des courbes de réponse exportées ; au-delà du dernier point d'une courbe, les dépenses sont considérées comme totalement saturées. La synergie entre canaux est incluse et suit la réponse de chaque canal. `` |
| draft | `page.scenario.against` | `` {change} vs {current} `` | `` {change} vs {current} `` |
| draft | `page.scenario.current` | `` current ``<br>today's spend, after vs | `` actuel `` |
| draft | `page.scenario.same` | `` same as current `` | `` identique à l'actuel `` |
| draft | `page.scenario.beyond` | `` beyond curve `` | `` au-delà de la courbe `` |
| draft | `page.scenario.total` | `` Total spend `` | `` Dépenses totales `` |
| draft | `page.scenario.change_in` | `` Change in {outcome} `` | `` Variation ({outcome}) `` |
| draft | `page.scenario.after_extra` | `` After the extra spend `` | `` Après les dépenses supplémentaires `` |
| draft | `page.scenario.with_saved` | `` With the spend saved `` | `` Avec les dépenses économisées `` |
| draft | `page.scenario.models_gain_after` | `` Models with a gain after spend `` | `` Modèles avec un gain après dépenses `` |
| draft | `page.scenario.p_gain_after` | `` P(gain after spend) `` | `` P(gain après dépenses) `` |
| draft | `page.scenario.roi` | `` Scenario ROI `` | `` ROI du scénario `` |
| draft | `page.scenario.not_revenue` | `` Total spend changes by {change}. The outcome {count, select, true {is a count} other {isn't recorded as revenue}}, so the spend can't be taken off it. `` | `` Les dépenses totales varient de {change}. Le résultat {count, select, true {est une quantité} other {n'est pas enregistré comme un chiffre d'affaires}} : les dépenses ne peuvent donc pas en être déduites. `` |
| draft | `page.scenario.how_models` | `` The interval is the range across {n} Pareto-optimal Robyn models, and the count is how many of them show a gain: model-selection spread, not a posterior. `` | `` L'intervalle est l'étendue sur {n} modèles Robyn Pareto-optimaux, et le nombre indique combien d'entre eux montrent un gain : écart de sélection de modèles, et non une loi a posteriori. `` |
| draft | `page.scenario.how_none` | `` No posterior draws were exported, so there is no interval. `` | `` Aucun tirage a posteriori n'a été exporté : il n'y a donc pas d'intervalle. `` |
| draft | `page.scenario.how_draws` | `` P(gain) is the share of {n} posterior draws in which the outcome rises. `` | `` P(gain) est la part des {n} tirages a posteriori où le résultat augmente. `` |
| draft | `page.scenario.nothing` | `` At current spend nothing changes; move a slider to try a budget. `` | `` Aux dépenses actuelles, rien ne change ; déplacez un curseur pour essayer un budget. `` |
| draft | `page.scenario.take` | `` This budget changes {outcome} by {change}{how, select, models {, a gain in {count} of {of} models} draws {, a gain in {share} of posterior draws} other {}}. `` | `` Ce budget fait varier le résultat ({outcome}) de {change}{how, select, models {, un gain dans {count} modèles sur {of}} draws {, un gain dans {share} des tirages a posteriori} other {}}. `` |
| draft | `page.scenario.net` | `` {more, select, true {After the extra {spend} of spend} other {With the saving of {spend}}} that is {net}{how, select, models {, a gain in {count} of {of} models} draws {, a gain in {share} of posterior draws} other {}}, before the cost of the products sold. `` | `` {more, select, true {Après {spend} de dépenses supplémentaires} other {Avec {spend} de dépenses économisées}}, cela fait {net}{how, select, models {, un gain dans {count} modèles sur {of}} draws {, un gain dans {share} des tirages a posteriori} other {}}, avant le coût des produits vendus. `` |
| draft | `page.optimiser.by_grade` | `` By grade `` | `` Selon le niveau `` |
| draft | `page.optimiser.no_limit` | `` No limit `` | `` Sans limite `` |
| draft | `page.optimiser.lede` | `` The split of today's total budget that the model predicts does best, with each channel allowed to move by at most the chosen limit, or with no limit (spend still never goes past the end of a channel's curve). Tight limits often bind, and then the best-on-average and cautious plans are the same. `` | `` La répartition du budget total actuel qui donne le meilleur résultat selon le modèle, chaque canal pouvant bouger au plus de la limite choisie, ou sans limite (les dépenses ne dépassent jamais la fin de la courbe d'un canal). Des limites serrées sont souvent atteintes ; le plan le meilleur en moyenne et le plan prudent sont alors identiques. `` |
| draft | `page.optimiser.limit` | `` Limit per channel `` | `` Limite par canal `` |
| draft | `page.optimiser.budget` | `` Budget `` | `` Budget `` |
| draft | `page.optimiser.card` | `` Current vs recommended spend `` | `` Dépenses actuelles et recommandées `` |
| draft | `page.optimiser.current` | `` current `` | `` actuel `` |
| draft | `page.optimiser.best` | `` best on average `` | `` meilleur en moyenne `` |
| draft | `page.optimiser.cautious` | `` cautious `` | `` prudent `` |
| draft | `page.optimiser.chart` | `` Current, best-on-average and cautious spend per channel. {line} `` | `` Dépenses actuelles, meilleures en moyenne et prudentes par canal. {line} `` |
| draft | `page.optimiser.one_plan` | `` No draws were exported, so only the plan that is best on average is shown. `` | `` Aucun tirage n'a été exporté : seul le plan le meilleur en moyenne est affiché. `` |
| draft | `page.plan.mean` | `` Best on average `` | `` Meilleur en moyenne `` |
| draft | `page.plan.p10` | `` Cautious (best 10th percentile) `` | `` Prudent (meilleur 10e centile) `` |
| draft | `page.plan.mean_note` | `` Maximises the expected outcome. `` | `` Maximise le résultat attendu. `` |
| draft | `page.plan.p10_note` | `` Maximises the outcome in a bad case: the 10th percentile across {models, select, true {{n} models} other {posterior draws}}. Gives up some expected gain to protect the downside. `` | `` Maximise le résultat dans un cas défavorable : le 10e centile sur {models, select, true {{n} modèles} other {les tirages a posteriori}}. Renonce à une partie du gain attendu pour limiter le risque. `` |
| draft | `page.plan.gain` | `` Expected gain `` | `` Gain attendu `` |
| draft | `page.plan.p10_gain` | `` 10th-percentile gain `` | `` Gain au 10e centile `` |
| draft | `page.plan.roi` | `` ROI after `` | `` ROI après `` |
| draft | `page.plan.method` | `` Method: {method}. `` | `` Méthode : {method}. `` |
| draft | `page.compare.before` | `` Before you compare `` | `` Avant de comparer `` |
| draft | `page.compare.plain` | `` In plain English ``<br>a card that says the comparison in simple words: in plain language | `` En clair `` |
| draft | `page.compare.agree` | `` Do the models agree on each channel? `` | `` Les modèles s'accordent-ils sur chaque canal ? `` |
| draft | `page.compare.key` | `` ✓ agree: ROI intervals overlap by at least half of the narrower one. ✕ disagree: they don't overlap at all, or two models' medians have opposite signs. ? inconclusive: they overlap by less than half, or a model's interval is wider than its ROI, so it can't support either call. ``<br>use the words of page.agree.agree, page.agree.disagree and page.agree.inconclusive | `` ✓ d'accord : les intervalles de ROI se recoupent sur au moins la moitié du plus étroit. ✕ en désaccord : ils ne se recoupent pas du tout, ou les médianes de deux modèles sont de signes opposés. ? non concluant : ils se recoupent sur moins de la moitié, ou l'intervalle d'un modèle est plus large que son ROI et ne permet donc aucune conclusion. `` |
| draft | `page.compare.model_roi` | `` {model} ROI `` | `` ROI {model} `` |
| draft | `page.compare.pairs` | `` Pairs: {list}. `` | `` Paires : {list}. `` |
| draft | `page.compare.pair` | `` {a} vs {b} {verdict} `` | `` {a} vs {b} {verdict} `` |
| draft | `page.compare.outlier` | `` {model} is the outlier. `` | `` {model} s'écarte des autres. `` |
| draft | `page.compare.ranking` | `` Ranking by ROI `` | `` Classement par ROI `` |
| draft | `page.compare.same_order` | `` {n, plural, =2 {Both models rank} other {Every model ranks}} the channels in the same order. `` | `` {n, plural, =2 {Les deux modèles classent} other {Tous les modèles classent}} les canaux dans le même ordre. `` |
| draft | `page.compare.other_order` | `` The models rank channels differently{swaps, select, true {: they swap {pairs}} other {}}. `` | `` Les modèles ne classent pas les canaux dans le même ordre{swaps, select, true { : ils inversent {pairs}} other {}}. `` |
| draft | `page.compare.advice` | `` Budget advice `` | `` Conseils budgétaires `` |
| draft | `page.compare.opposed` | `` Their optimisers pull some channels in opposite directions. `` | `` Leurs optimiseurs tirent certains canaux dans des sens opposés. `` |
| draft | `page.compare.same_way` | `` Their optimisers point the same way. `` | `` Leurs optimiseurs vont dans le même sens. `` |
| draft | `page.compare.fit` | `` Fit on the same holdout window `` | `` Ajustement sur la même période de test `` |
| draft | `page.compare.not_clean` | `` Not a clean holdout `` | `` Test non étanche `` |
| draft | `page.evidence.lede` | `` Evidence beside the MMMs, never part of the comparison's verdicts. A no-media forecast is a benchmark: an MMM should predict held-out weeks better than it, or its media effects aren't helping. Multi-touch attribution (MTA) is a digital cross-check: correlational, and blind to offline media. Experiments (lift tests) remain the strongest evidence. `` | `` Des éléments à côté des MMM, qui n'entrent jamais dans les verdicts de la comparaison. Une prévision sans médias sert de référence : un MMM devrait prédire les semaines mises de côté mieux qu'elle, sinon ses effets média n'apportent rien. L'attribution multi-touch (MTA) est un recoupement numérique : corrélationnel, et aveugle aux médias hors ligne. Les tests (mesure d'effet) restent les preuves les plus solides. `` |
| draft | `page.media.better` | `` beats it ``<br>the model predicts better than the forecast without media | `` fait mieux `` |
| draft | `page.media.same` | `` about the same `` | `` à peu près égal `` |
| draft | `page.media.worse` | `` worse `` | `` fait moins bien `` |
| draft | `page.media.not_comparable` | `` not comparable `` | `` non comparable `` |
| draft | `page.bench.card` | `` What media adds ({n} held-out weeks, {dates}) `` | `` Ce qu'apportent les médias ({n} semaines mises de côté, {dates}) `` |
| draft | `page.bench.chart` | `` Held-out weeks: actual outcome, each model's prediction and the no-media forecast with its {level} interval. {line} `` | `` Semaines mises de côté : résultat réel, prédiction de chaque modèle et prévision sans médias avec son intervalle à {level}. {line} `` |
| draft | `page.bench.benchmark` | `` benchmark `` | `` référence `` |
| draft | `page.bench.controls` | `` Same controls as the MMMs, no media. `` | `` Mêmes variables de contrôle que les MMM, sans médias. `` |
| draft | `page.bench.context` | `` context `` | `` contexte `` |
| draft | `page.bench.history` | `` The outcome's own history only. `` | `` L'historique du résultat seul. `` |
| draft | `page.bench.forecast` | `` No-media forecast `` | `` Prévision sans médias `` |
| draft | `page.bench.interval` | `` No-media {level} interval `` | `` Intervalle à {level} sans médias `` |
| draft | `page.bench.arima` | `` Outcome-only ARIMA `` | `` ARIMA sur le résultat seul `` |
| draft | `page.bench.note` | `` The MMMs saw the held-out weeks' actual spend and controls; the no-media forecast saw the same controls but no media{dotted, select, true { (the dotted line is the outcome's own history alone)} other {}}. Beating it is necessary, not sufficient, evidence that the media effects are right. Benchmark: {name} ({engine}). `` | `` Les MMM ont vu les dépenses et les variables de contrôle réelles des semaines mises de côté ; la prévision sans médias a vu les mêmes variables de contrôle, mais aucun média{dotted, select, true { (la ligne pointillée est l'historique du résultat seul)} other {}}. Faire mieux qu'elle est nécessaire, mais ne suffit pas à montrer que les effets média sont justes. Référence : {name} ({engine}). `` |
| draft | `page.mta.card` | `` MTA cross-check `` | `` Recoupement avec la MTA `` |
| draft | `page.mta.care` | `` Read MTA with care `` | `` Lire la MTA avec prudence `` |
| draft | `page.mta.chart` | `` {what, select, count {MTA conversions per unit of spend} both {What MTA credits per unit of spend} other {MTA ROAS}} divided by each model's ROI, per channel and attribution method, on a log scale; 1 means they agree. {line} ``<br>count: the models explain a count, such as orders; both: some models explain a count and some money | `` {what, select, count {Conversions MTA par unité dépensée, divisées} both {Ce que la MTA attribue par unité dépensée, divisé} other {ROAS MTA divisé}} par le ROI de chaque modèle, par canal et par méthode d'attribution, en échelle logarithmique ; 1 signifie qu'ils concordent. {line} `` |
| draft | `page.mta.dark` | `` {names} {n, plural, one {is} other {are}} not measurable by MTA: no tracked touchpoints, as is usual for offline media. That is not evidence of zero effect; the MMMs and lift tests are the evidence there. `` | `` Non mesurable par la MTA : {names}. Aucun point de contact suivi, comme d'habitude pour les médias hors ligne. Cela n'indique pas un effet nul ; les preuves sont ici les MMM et les tests. `` |
| draft | `page.mta.unmeasured` | `` not measurable by MTA `` | `` non mesurable par la MTA `` |
| draft | `page.mta.ratio` | `` MTA ÷ {model} ROI `` | `` MTA ÷ ROI {model} `` |
| draft | `page.mta.axis` | `` {what, select, count {MTA conversions per unit of spend} both {MTA} other {MTA ROAS}} ÷ MMM ROI (log scale) `` | `` {what, select, count {Conversions MTA par unité dépensée} both {MTA} other {ROAS MTA}} ÷ ROI MMM (échelle log) `` |
| draft | `page.mta.tip` | `` MTA is {ratio}× its ROI `` | `` la MTA vaut {ratio}× son ROI `` |
| draft | `page.mta.same` | `` 1× = MTA and MMM agree `` | `` 1× = MTA et MMM concordent `` |
| draft | `page.health.lede` | `` Exported fit diagnostics, turned into a verdict. Check these before acting on any number. `` | `` Les diagnostics d'ajustement exportés, traduits en verdict. À vérifier avant d'agir sur un chiffre. `` |
| draft | `page.health.docs` | `` What each verdict means, in version {version} ``<br>a link to the page that defines them; a full stop follows | `` Ce que signifie chaque verdict, dans la version {version} (page en anglais) `` |
| draft | `page.health.warnings` | `` Warnings `` | `` Avertissements `` |
| draft | `page.health.rhat` | `` Max R-hat `` | `` R-hat max. `` |
| draft | `page.health.standard` | `` Shared standard `` | `` Norme commune `` |
| draft | `page.health.score` | `` Health score `` | `` Score de fiabilité `` |
| draft | `page.health.holdout` | `` Holdout `` | `` Période de test `` |
| draft | `page.health.not_compared` | `` {model} couldn't be compared with a forecast that uses no media, so this verdict leaves that check out. The {tab} tab says why. `` | `` {model} n'a pas pu être comparé à une prévision sans médias : ce verdict n'en tient donc pas compte. L'onglet « {tab} » indique pourquoi. `` |
| draft | `page.health.left_out` | `` left out `` | `` exclu `` |
| draft | `page.health.fails` | `` Fails the shared health standard, so none of its results are on this page. `` | `` N'atteint pas la norme de fiabilité commune : aucun de ses résultats n'est sur cette page. `` |

## The setup wizard

| | Key | English | Français |
|---|---|---|---|
| draft | `wizard.tab` | `` Rapid MMM setup ``<br>the browser tab | `` Configuration de Rapid MMM `` |
| draft | `wizard.setup` | `` Setup ``<br>beside the logo | `` Configuration `` |
| draft | `wizard.local` | `` Running on this computer only `` | `` Sur cet ordinateur uniquement `` |
| draft | `wizard.language` | `` Language ``<br>the menu's name, for screen readers | `` Langue `` |
| draft | `wizard.connecting` | `` Connecting… `` | `` Connexion… `` |
| draft | `wizard.steps` | `` Setup steps ``<br>for screen readers | `` Étapes de la configuration `` |
| draft | `wizard.step.about` | `` About you `` | `` À propos de vous `` |
| draft | `wizard.step.system` | `` System check `` | `` Contrôle du système `` |
| draft | `wizard.step.data` | `` Your data `` | `` Vos données `` |
| draft | `wizard.step.check` | `` Data check `` | `` Contrôle des données `` |
| draft | `wizard.step.dashboard` | `` Dashboard `` | `` Tableau de bord `` |
| draft | `wizard.step.of` | `` Step {n} of {of} ``<br>above the heading on a phone | `` Étape {n} sur {of} `` |
| draft | `wizard.step.done` | `` {step}, done ``<br>for screen readers, in place of the tick | `` {step}, terminé `` |
| draft | `wizard.step.not_ready` | `` {step}, data not ready ``<br>For screen readers, in place of the warning sign after "Continue anyway". | `` {step}, données pas prêtes `` |
| draft | `wizard.stuck` | `` Stuck? Ask the community `` | `` Un blocage ? Demandez à la communauté `` |
| draft | `wizard.new_tab` | `` {link}, opens in a new tab ``<br>links to another site, for screen readers | `` {link}, s'ouvre dans un nouvel onglet `` |
| draft | `wizard.to_correct` | `` {n, plural, one {# thing to correct} other {# things to correct}} ``<br>above the list of a screen's errors | `` {n, plural, one {# point à corriger} other {# points à corriger}} `` |
| draft | `wizard.why` | `` Why: `` | `` Pourquoi : `` |
| draft | `wizard.what_to_do` | `` What to do: `` | `` Que faire : `` |
| draft | `wizard.back` | `` Back `` | `` Retour `` |
| draft | `wizard.continue` | `` Continue `` | `` Continuer `` |
| draft | `wizard.copy` | `` Copy ``<br>beside a command | `` Copier `` |
| draft | `wizard.copied` | `` Copied ``<br>the same button, once it's pressed | `` Copié `` |
| draft | `wizard.in_english` | `` In English: ``<br>before a sentence that has no French yet | `` En anglais : `` |
| draft | `wizard.bug` | `` Something went wrong inside Rapid MMM. This is a bug, not something you did. Please report it at {address} with the details below. `` | `` Une erreur s'est produite dans Rapid MMM. C'est un bug, pas une erreur de votre part. Merci de le signaler sur {address} avec les détails ci-dessous. `` |
| draft | `wizard.about.title` | `` Welcome. A few questions first `` | `` Bienvenue. Quelques questions d'abord `` |
| draft | `wizard.about.what` | `` This setup checks this computer and your weekly data file. It installs nothing and fits no model. `` | `` Cette configuration contrôle cet ordinateur et votre fichier de données hebdomadaires. Elle n'installe rien et n'ajuste aucun modèle. `` |
| draft | `wizard.about.optional` | `` All optional. Your answers stay on this computer. `` | `` Tout est facultatif. Vos réponses restent sur cet ordinateur. `` |
| draft | `wizard.about.you` | `` You `` | `` Vous `` |
| draft | `wizard.about.name` | `` Your name `` | `` Votre nom `` |
| draft | `wizard.about.name_help` | `` Shown on your reports' prepared by line. Without a name, there is no line. `` | `` Affiché sur la ligne « Préparé par » de vos rapports. Sans nom, la ligne n'apparaît pas. `` |
| draft | `wizard.about.email` | `` Email `` | `` E-mail `` |
| draft | `wizard.about.email_help` | `` Optional. Shown beside your name on your reports' prepared by line. Kept on this computer; Rapid MMM never sends it. `` | `` Facultatif. Affiché à côté de votre nom sur la ligne « Préparé par » de vos rapports. Conservé sur cet ordinateur ; Rapid MMM ne l'envoie jamais. `` |
| draft | `wizard.about.email_wrong` | `` This doesn't look like an email address. Correct it, or leave the field empty. `` | `` Cela ne ressemble pas à une adresse e-mail. Corrigez-la, ou laissez le champ vide. `` |
| draft | `wizard.about.apps` | `` Which AI apps do you subscribe to? `` | `` À quelles applications d'IA avez-vous un abonnement ? `` |
| draft | `wizard.about.apps_help` | `` The last screen then shows how to connect them. `` | `` Le dernier écran vous montrera comment les connecter. `` |
| draft | `wizard.about.app.other` | `` Other `` | `` Autre `` |
| draft | `wizard.about.app.none` | `` None yet `` | `` Aucun pour l'instant `` |
| draft | `wizard.about.use` | `` How do you use them? `` | `` Comment les utilisez-vous ? `` |
| draft | `wizard.about.use.desktop` | `` Desktop app `` | `` Application de bureau `` |
| draft | `wizard.about.use.web` | `` Web only `` | `` Sur le web uniquement `` |
| draft | `wizard.about.use.both` | `` Both `` | `` Les deux `` |
| draft | `wizard.about.web_only` | `` Rapid MMM connects to desktop apps today. With web only, you use the report and the dashboard, and can connect an app later. `` | `` Rapid MMM se connecte aujourd'hui aux applications de bureau. Sur le web uniquement, vous utilisez le rapport et le tableau de bord, et vous pourrez connecter une application plus tard. `` |
| draft | `wizard.about.next` | `` Check this computer `` | `` Contrôler cet ordinateur `` |
| draft | `wizard.about.skip` | `` Skip for now `` | `` Passer `` |
| draft | `wizard.about.delete` | `` Delete my details `` | `` Supprimer mes informations `` |
| draft | `wizard.about.deleted` | `` Your name, email and AI apps are deleted. `` | `` Votre nom, votre e-mail et vos applications d'IA sont supprimés. `` |
| draft | `wizard.system.title` | `` Let's check this computer `` | `` Contrôlons cet ordinateur `` |
| draft | `wizard.system.running` | `` Checking this computer. The first time can take a few minutes. `` | `` Contrôle de cet ordinateur en cours. La première fois, cela peut prendre quelques minutes. `` |
| draft | `wizard.system.checking` | `` Checking {engine}… `` | `` Contrôle de {engine}… `` |
| draft | `wizard.system.checking_in` | `` Checking {engine} in {env}… `` | `` Contrôle de {engine} dans {env}… `` |
| draft | `wizard.system.can_read` | `` You can read results on this computer `` | `` Vous pouvez consulter des résultats sur cet ordinateur `` |
| draft | `wizard.system.cannot_read` | `` This computer can't show results yet ``<br>a heading; one of the next three goes under it | `` Cet ordinateur ne peut pas encore afficher de résultats `` |
| draft | `wizard.system.why.python` | `` Rapid MMM is using Python {version}, and needs {needed} or later. `` | `` Rapid MMM utilise Python {version}, et demande la version {needed} ou ultérieure. `` |
| draft | `wizard.system.why.models` | `` The models in {folder} don't load. `` | `` Les modèles de {folder} ne se chargent pas. `` |
| draft | `wizard.system.why.folder` | `` This account can't write to {folder}. Choose another folder: set RAPID_MMM_HOME to it. `` | `` Ce compte ne peut pas écrire dans {folder}. Choisissez un autre dossier : indiquez-le dans RAPID_MMM_HOME. `` |
| draft | `wizard.system.fix_first` | `` Fix this, then check again. The next steps need it. `` | `` Corrigez ce point, puis relancez le contrôle. Les étapes suivantes en ont besoin. `` |
| draft | `wizard.system.again` | `` Check again `` | `` Relancer le contrôle `` |
| draft | `wizard.system.cpu` | `` Processor `` | `` Processeur `` |
| draft | `wizard.system.avx2.yes` | `` AVX2: yes `` | `` AVX2 : oui `` |
| draft | `wizard.system.avx2.no` | `` AVX2: no `` | `` AVX2 : non `` |
| draft | `wizard.system.avx2.unknown` | `` AVX2: unknown `` | `` AVX2 : inconnu `` |
| draft | `wizard.system.avx2.note` | `` Meridian needs it. The other engines don't. `` | `` Meridian en a besoin, pas les autres moteurs. `` |
| draft | `wizard.system.avx2.unneeded` | `` AVX2: not needed ``<br>on an ARM processor | `` AVX2 : pas nécessaire `` |
| draft | `wizard.system.avx2.unneeded_note` | `` Only Intel and AMD processors need it, for Meridian. `` | `` Seuls les processeurs Intel et AMD en ont besoin, pour Meridian. `` |
| draft | `wizard.system.memory` | `` Memory `` | `` Mémoire `` |
| draft | `wizard.system.gb` | `` {n} GB ``<br>memory or free disk space | `` {n} Go `` |
| draft | `wizard.system.memory.low` | `` Under the {least} GB minimum for fitting models. Reading results needs less. `` | `` En dessous du minimum de {least} Go pour ajuster des modèles. Consulter des résultats en demande moins. `` |
| draft | `wizard.system.memory.some` | `` Fit one engine at a time, with other apps closed. {good} GB is recommended. `` | `` Ajustez un moteur à la fois, en fermant les autres applications. {good} Go sont recommandés. `` |
| draft | `wizard.system.memory.enough` | `` Enough to fit models. `` | `` Suffisant pour ajuster des modèles. `` |
| draft | `wizard.system.disk` | `` Free disk space `` | `` Espace disque libre `` |
| draft | `wizard.system.disk.some` | `` {two} GB is recommended for hb and PyMC-Marketing, {four} GB for all four engines. ``<br>gigabytes for two engines, and for all four | `` {two} Go sont recommandés pour hb et PyMC-Marketing, {four} Go pour les quatre moteurs. `` |
| draft | `wizard.system.disk.enough` | `` Enough for all four engines. `` | `` Suffisant pour les quatre moteurs. `` |
| draft | `wizard.system.unread` | `` Couldn't be read ``<br>memory or disk space, when the system doesn't say | `` Lecture impossible `` |
| draft | `wizard.system.python` | `` Python `` | `` Python `` |
| draft | `wizard.system.python.note` | `` Rapid MMM needs {needed} or later. `` | `` Rapid MMM demande la version {needed} ou ultérieure. `` |
| draft | `wizard.system.r` | `` R `` | `` R `` |
| draft | `wizard.system.r.ready` | `` Installed, with Robyn {version} ``<br>the version of Robyn, in R | `` Installé, avec Robyn {version} `` |
| draft | `wizard.system.r.half` | `` Installed, without the Robyn package `` | `` Installé, sans le package Robyn `` |
| draft | `wizard.system.r.none` | `` Not found `` | `` Introuvable `` |
| draft | `wizard.system.r.note` | `` Only Robyn needs it. `` | `` Seul Robyn en a besoin. `` |
| draft | `wizard.system.engines` | `` Engines `` | `` Moteurs `` |
| draft | `wizard.system.engines.what` | `` An engine fits the models. You need none to check your data or read results. Two are recommended, so that their answers can be compared. `` | `` Un moteur ajuste les modèles. Vous n'en avez pas besoin pour contrôler vos données ou consulter des résultats. Deux sont recommandés, pour pouvoir comparer leurs réponses. `` |
| draft | `wizard.system.col.engine` | `` Engine `` | `` Moteur `` |
| draft | `wizard.system.col.status` | `` Status `` | `` Statut `` |
| draft | `wizard.system.col.fix` | `` To get it ready ``<br>a table's column: what to do | `` À faire `` |
| draft | `wizard.system.hb` | `` hb, Rapid MMM's own engine `` | `` hb, le moteur de Rapid MMM `` |
| draft | `wizard.system.status.ready` | `` Ready `` | `` Prêt `` |
| draft | `wizard.system.status.missing` | `` Not installed `` | `` Non installé `` |
| draft | `wizard.system.status.broken` | `` Installed, not ready `` | `` Installé, mais pas prêt `` |
| draft | `wizard.system.status.unavailable` | `` Can't run here `` | `` Ne peut pas fonctionner ici `` |
| draft | `wizard.system.own_env` | `` In its own environment, {env} `` | `` Dans son propre environnement, {env} `` |
| draft | `wizard.system.step.avx2` | `` It needs AVX2, which this processor doesn't have. You can fit it on Google Colab instead. `` | `` Il a besoin d'AVX2, que ce processeur n'a pas. Vous pouvez l'ajuster sur Google Colab. `` |
| draft | `wizard.system.colab` | `` How to use Colab ``<br>a link to the guide, which is in English | `` Comment utiliser Colab (page en anglais) `` |
| draft | `wizard.system.step.python` | `` It doesn't run on Python {version}. This command makes an environment with a version it runs on: `` | `` Il ne fonctionne pas avec Python {version}. Cette commande crée un environnement avec une version compatible : `` |
| draft | `wizard.system.step.broken` | `` Python can't load it. To reinstall it: `` | `` Python n'arrive pas à le charger. Pour le réinstaller : `` |
| draft | `wizard.system.step.arviz` | `` ArviZ {version} is installed, and PyMC-Marketing needs a version before 1.4. To reinstall both: `` | `` ArviZ {version} est installé, et PyMC-Marketing demande une version antérieure à la 1.4. Pour réinstaller les deux : `` |
| draft | `wizard.system.step.unchecked` | `` Loading it took more than {seconds} seconds, so the check stopped waiting. To try it yourself: `` | `` Son chargement a pris plus de {seconds} secondes, et le contrôle a cessé d'attendre. Pour essayer vous-même : `` |
| draft | `wizard.system.step.r` | `` R isn't installed. Get it from {address}, then run this in R: `` | `` R n'est pas installé. Téléchargez-le sur {address}, puis exécutez ceci dans R : `` |
| draft | `wizard.system.step.r_package` | `` R has no Robyn package. Run this in R: `` | `` R n'a pas le package Robyn. Exécutez ceci dans R : `` |
| draft | `wizard.system.step.robyn` | `` Its Python package isn't installed. Run this {windows, select, yes {in PowerShell} other {in a terminal}}: ``<br>Robyn's Python package | `` Son package Python n'est pas installé. Exécutez ceci {windows, select, yes {dans PowerShell} other {dans un terminal}} : `` |
| draft | `wizard.system.no_install` | `` The wizard doesn't install engines yet. Copy a command, run it {windows, select, yes {in PowerShell} other {in a terminal}}, then check again. `` | `` L'assistant de configuration n'installe pas encore les moteurs. Copiez une commande, exécutez-la {windows, select, yes {dans PowerShell} other {dans un terminal}}, puis relancez le contrôle. `` |
| draft | `wizard.system.fewer.none` | `` No engine is ready. With fewer than two, agreement can't be checked. A grade above Unclear needs that check, and others. `` | `` Aucun moteur n'est prêt. Avec moins de deux moteurs, l'accord ne peut pas être vérifié. Un niveau de preuve supérieur à « Incertain » demande cette vérification, et d'autres. `` |
| draft | `wizard.system.fewer.one` | `` 1 engine is ready. With fewer than two, agreement can't be checked. A grade above Unclear needs that check, and others. `` | `` 1 moteur est prêt. Avec moins de deux moteurs, l'accord ne peut pas être vérifié. Un niveau de preuve supérieur à « Incertain » demande cette vérification, et d'autres. `` |
| draft | `wizard.system.can_go_on` | `` You can still continue: checking your data needs no engine. `` | `` Vous pouvez quand même continuer : le contrôle de vos données ne demande aucun moteur. `` |
| draft | `wizard.system.forecast.ready` | `` No-media forecast: installed. It can judge a model only on weeks left out of the fit, and this setup leaves none out yet. `` | `` Prévision sans médias : installée. Elle ne peut juger un modèle que sur des semaines exclues de l'ajustement, et cette configuration n'en exclut pas encore. `` |
| draft | `wizard.system.forecast.missing` | `` No-media forecast: not installed. It can judge a model only on weeks left out of the fit, and this setup leaves none out yet, so it can wait. To add it: ``<br>its command follows | `` Prévision sans médias : non installée. Elle ne peut juger un modèle que sur des semaines exclues de l'ajustement, et cette configuration n'en exclut pas encore : cela peut attendre. Pour l'ajouter : `` |
| draft | `wizard.system.stop_first` | `` Stop the wizard and quit any AI app that uses Rapid MMM before you run it: it replaces files they have open. ``<br>under a command, on Windows | `` Avant de l'exécuter, arrêtez l'assistant de configuration et quittez toute application d'IA qui utilise Rapid MMM : la commande remplace des fichiers qu'ils ont ouverts. `` |
| draft | `wizard.lost.used` | `` This address has already been used. ``<br>the address opened a second time; the next two follow Why: and What to do: | `` Cette adresse a déjà été utilisée. `` |
| draft | `wizard.lost.used.why` | `` it works once, so that nobody else can open your setup with it. `` | `` elle ne fonctionne qu'une fois, pour que personne d'autre ne puisse ouvrir votre configuration. `` |
| draft | `wizard.lost.used.next` | `` run {command} again; your answers are saved. `` | `` exécutez à nouveau {command} ; vos réponses sont enregistrées. `` |
| draft | `wizard.lost.incomplete` | `` This address isn't complete. `` | `` Cette adresse est incomplète. `` |
| draft | `wizard.lost.incomplete.why` | `` the key at its end is missing or was cut short. `` | `` la clé placée à la fin manque ou a été coupée. `` |
| draft | `wizard.lost.incomplete.next` | `` copy the whole address from the terminal, or run {command} again. `` | `` copiez l'adresse entière depuis le terminal, ou exécutez à nouveau {command}. `` |
| draft | `wizard.lost.not_connected` | `` This page isn't connected to the wizard. ``<br>left open from an earlier start | `` Cette page n'est pas reliée à l'assistant de configuration. `` |
| draft | `wizard.lost.not_connected.why` | `` the wizard was started again since, or the page was opened without its key. `` | `` il a été relancé depuis, ou la page a été ouverte sans sa clé. `` |
| draft | `wizard.lost.not_connected.next` | `` run {command} again; your answers are saved. `` | `` exécutez à nouveau {command} ; vos réponses sont enregistrées. `` |
| draft | `wizard.lost.stopped` | `` The wizard isn't running. `` | `` L'assistant de configuration n'est plus en marche. `` |
| draft | `wizard.lost.stopped.why` | `` the command in the terminal has stopped. `` | `` la commande s'est arrêtée dans le terminal. `` |
| draft | `wizard.lost.stopped.next` | `` run {command} again; your answers are saved. `` | `` exécutez à nouveau {command} ; vos réponses sont enregistrées. `` |
| draft | `wizard.lost.broken` | `` This page stopped working. ``<br>a fault in the page itself; {error} is the browser's own message | `` Cette page a cessé de fonctionner. `` |
| draft | `wizard.lost.broken.why` | `` {error} `` | `` {error} `` |
| draft | `wizard.lost.broken.next` | `` run {command} again; your answers are saved. `` | `` exécutez à nouveau {command} ; vos réponses sont enregistrées. `` |
| draft | `wizard.data.title` | `` Add your data `` | `` Ajoutez vos données `` |
| draft | `wizard.data.drop` | `` Drop your CSV file here `` | `` Déposez votre fichier CSV ici `` |
| draft | `wizard.data.choose` | `` Choose a file `` | `` Choisir un fichier `` |
| draft | `wizard.data.what_file` | `` CSV, one row per week, or per week and region. It stays on this computer. `` | `` CSV, une ligne par semaine, ou par semaine et par région. Il reste sur cet ordinateur. `` |
| draft | `wizard.data.needs` | `` What the file needs to hold ``<br>A link; the French says that the page is in English. | `` Ce que le fichier doit contenir (page en anglais) `` |
| draft | `wizard.data.several` | `` Choose one file. It must hold all the columns. `` | `` Choisissez un seul fichier. Il doit contenir toutes les colonnes. `` |
| draft | `wizard.data.copying` | `` Copying {file}… `` | `` Copie de {file}… `` |
| draft | `wizard.data.file` | `` {file}: {n} columns `` | `` {file} : {n} colonnes `` |
| draft | `wizard.data.another` | `` Choose another file `` | `` Choisir un autre fichier `` |
| draft | `wizard.data.copied` | `` A copy is kept in {folder}. Your own file isn't changed. When yours changes, choose it again. `` | `` Une copie est conservée dans {folder}. Votre fichier n'est pas modifié. S'il change, choisissez-le à nouveau. `` |
| draft | `wizard.data.read_there` | `` Read where it is, in {folder}. Nothing is copied. ``<br>For a file named in the terminal. | `` Lu à son emplacement, dans {folder}. Rien n'est copié. `` |
| draft | `wizard.data.converted` | `` The engines read plain CSV, so they get a second copy with these changes: ``<br>Above a list of the changes. | `` Les moteurs ne lisent que du CSV simple. Ils reçoivent donc une seconde copie, avec ces modifications : `` |
| draft | `wizard.data.change.encoding` | `` text saved as {encoding}, now UTF-8 `` | `` texte enregistré en {encoding}, maintenant en UTF-8 `` |
| draft | `wizard.data.change.semicolons` | `` semicolons between columns, now commas `` | `` points-virgules entre les colonnes, remplacés par des virgules `` |
| draft | `wizard.data.change.tabs` | `` tabs between columns, now commas `` | `` tabulations entre les colonnes, remplacées par des virgules `` |
| draft | `wizard.data.change.names` | `` spaces around column names, removed `` | `` espaces autour des noms de colonnes, supprimés `` |
| draft | `wizard.data.change.commas` | `` decimal commas, now points `` | `` virgules décimales, remplacées par des points `` |
| draft | `wizard.data.comma` | `` Is the comma in {number} a decimal comma? ``<br>A question; the two buttons under it answer it. | `` La virgule dans {number} est-elle une virgule décimale ? `` |
| draft | `wizard.data.comma.what` | `` Your file isn't changed: the answer is applied to the copy. `` | `` Votre fichier n'est pas modifié : la réponse s'applique à la copie. `` |
| draft | `wizard.data.comma.yes` | `` Yes, it means {number} `` | `` Oui, cela veut dire {number} `` |
| draft | `wizard.data.comma.no` | `` No `` | `` Non `` |
| draft | `wizard.data.comma.then` | `` Then take the commas out of the numbers in the file, and choose it again. ``<br>After "No". | `` Supprimez alors les virgules des nombres dans le fichier, puis choisissez-le à nouveau. `` |
| draft | `wizard.data.two_things` | `` Two things about this file `` | `` Deux remarques sur ce fichier `` |
| draft | `wizard.data.comma.later` | `` The numbers have commas, as in {number}. You can leave them: this page will ask how to read them. `` | `` Les nombres contiennent des virgules, comme {number}. Vous pouvez les laisser : cette page vous demandera comment les lire. `` |
| draft | `wizard.data.columns` | `` What is in each column? `` | `` Que contient chaque colonne ? `` |
| draft | `wizard.data.columns.what` | `` Every column needs a role. Change any suggestion that is wrong. `` | `` Chaque colonne doit avoir un rôle. Modifiez toute suggestion erronée. `` |
| draft | `wizard.data.col.column` | `` Column `` | `` Colonne `` |
| draft | `wizard.data.col.examples` | `` Examples `` | `` Exemples `` |
| draft | `wizard.data.col.role` | `` Role `` | `` Rôle `` |
| draft | `wizard.data.col.channel` | `` Channel name `` | `` Nom du canal `` |
| draft | `wizard.data.role.choose` | `` Choose a role `` | `` Choisir un rôle `` |
| draft | `wizard.data.role.date` | `` Date `` | `` Date `` |
| draft | `wizard.data.role.outcome` | `` Outcome `` | `` Résultat `` |
| draft | `wizard.data.role.geo` | `` Region `` | `` Région `` |
| draft | `wizard.data.role.population` | `` Population `` | `` Population `` |
| draft | `wizard.data.role.channel` | `` Media spend `` | `` Dépenses média `` |
| draft | `wizard.data.role.control` | `` Control `` | `` Variable de contrôle `` |
| draft | `wizard.data.role.none` | `` Don't use `` | `` Ne pas utiliser `` |
| draft | `wizard.data.suggested` | `` Suggested from its name `` | `` Suggéré d'après son nom `` |
| draft | `wizard.data.means` | `` What each role means ``<br>Opens the list of what each role means. | `` Ce que signifie chaque rôle `` |
| draft | `wizard.data.means.date` | `` The first day of each week. `` | `` Le premier jour de chaque semaine. `` |
| draft | `wizard.data.means.outcome` | `` What the models explain, such as revenue or orders. `` | `` Ce que les modèles expliquent, comme le chiffre d'affaires ou les commandes. `` |
| draft | `wizard.data.means.geo` | `` Which region the row is about. `` | `` La région que concerne la ligne. `` |
| draft | `wizard.data.means.population` | `` How many people live in the region. `` | `` Le nombre d'habitants de la région. `` |
| draft | `wizard.data.means.channel` | `` What one of your channels cost that week. `` | `` Ce qu'un de vos canaux a coûté cette semaine-là. `` |
| draft | `wizard.data.means.control` | `` Something other than your media that moves sales, such as price, promotions or holidays. `` | `` Ce qui fait varier les ventes en dehors de vos médias, comme le prix, les promotions ou les jours fériés. `` |
| draft | `wizard.data.means.none` | `` Left out of the models. `` | `` Exclue des modèles. `` |
| draft | `wizard.data.hint.price` | `` Looks like a price. Usually a control. `` | `` Semble être un prix. En général, une variable de contrôle. `` |
| draft | `wizard.data.hint.promotion` | `` Looks like a promotion. Usually a control. `` | `` Semble être une promotion. En général, une variable de contrôle. `` |
| draft | `wizard.data.hint.distribution` | `` Looks like distribution. Usually a control. `` | `` Semble être la distribution. En général, une variable de contrôle. `` |
| draft | `wizard.data.hint.availability` | `` Looks like product availability. Usually a control. `` | `` Semble être la disponibilité des produits. En général, une variable de contrôle. `` |
| draft | `wizard.data.hint.weather` | `` Looks like the weather. Usually a control. `` | `` Semble être la météo. En général, une variable de contrôle. `` |
| draft | `wizard.data.hint.economy` | `` Looks like the economy. Usually a control. `` | `` Semble être l'économie. En général, une variable de contrôle. `` |
| draft | `wizard.data.hint.event` | `` Looks like an event or a holiday. Usually a control. `` | `` Semble être un événement ou un jour férié. En général, une variable de contrôle. `` |
| draft | `wizard.data.hint.competitor` | `` Looks like a competitor's. Usually a control. `` | `` Semble concerner un concurrent. En général, une variable de contrôle. `` |
| draft | `wizard.data.hint.activity` | `` Looks like media activity, not spend. Usually "Don't use", since this setup reads spend. `` | `` Semble être une activité média, pas une dépense. En général « Ne pas utiliser », car cette configuration lit les dépenses. `` |
| draft | `wizard.data.hint.spend` | `` Looks like money spent. Media spend if it paid for your own advertising, otherwise "Don't use". `` | `` Semble être une somme dépensée. « Dépenses média » si elle a payé votre propre publicité, sinon « Ne pas utiliser ». `` |
| draft | `wizard.data.hint.brand` | `` Looks like a brand measure. Media may move it, so as a control it can take their credit. `` | `` Semble être un indicateur de marque. Les médias peuvent le faire varier : comme variable de contrôle, il peut prendre une partie de leur effet. `` |
| draft | `wizard.data.hint.demand` | `` Looks like demand your media may bring in. Usually "Don't use", since it can take their credit. `` | `` Semble être une demande que vos médias peuvent générer. En général « Ne pas utiliser », car elle peut prendre une partie de leur effet. `` |
| draft | `wizard.data.hint.result` | `` Looks like another result. Usually "Don't use", since it moves with the outcome. `` | `` Semble être un autre résultat. En général « Ne pas utiliser », car il évolue avec le résultat. `` |
| draft | `wizard.data.hint.date` | `` Looks like part of the date. Usually "Don't use", since the engines read the season from the date. `` | `` Semble être une partie de la date. En général « Ne pas utiliser », car les moteurs lisent la saison dans la date. `` |
| draft | `wizard.data.hint.region` | `` Looks like the region. Choose Region if the file has one row per week and region. `` | `` Semble être la région. Choisissez « Région » si le fichier compte une ligne par semaine et par région. `` |
| draft | `wizard.data.hint.population` | `` Looks like a population. Choose Population if the data is by region. `` | `` Semble être une population. Choisissez « Population » si les données sont par région. `` |
| draft | `wizard.data.hint.unnamed` | `` This column has no name. It's often a row number. Usually "Don't use". `` | `` Cette colonne n'a pas de nom. C'est souvent un numéro de ligne. En général « Ne pas utiliser ». `` |
| draft | `wizard.data.hint.unknown` | `` The name doesn't say what it is. A control if it moves sales and your media don't cause it, otherwise "Don't use". `` | `` Le nom ne dit pas ce que c'est. Une variable de contrôle si elle fait varier les ventes sans être causée par vos médias, sinon « Ne pas utiliser ». `` |
| draft | `wizard.data.hint.theirs` | `` {column} looks like a competitor's. As your own media, a model would credit your sales to spend that isn't yours. Make it a control, unless the name means something else. ``<br>Under a competitor's column that was set as media spend. | `` {column} semble concerner un concurrent. Si vous en faites un de vos médias, un modèle attribuera vos ventes à des dépenses qui ne sont pas les vôtres. Faites-en une variable de contrôle, sauf si le nom veut dire autre chose. `` |
| draft | `wizard.data.no_population` | `` No column holds the regions' population, so Meridian uses 1 for every region, in a copy of the data that only it reads. `` | `` Aucune colonne ne contient la population des régions : Meridian utilise donc 1 pour chaque région, dans une copie des données qu'il est seul à lire. `` |
| draft | `wizard.data.kind` | `` Is the outcome money or a count? `` | `` Le résultat est-il un montant ou une quantité ? `` |
| draft | `wizard.data.kind.money` | `` Money, such as revenue `` | `` Un montant, comme le chiffre d'affaires `` |
| draft | `wizard.data.kind.count` | `` A count, such as orders `` | `` Une quantité, comme les commandes `` |
| draft | `wizard.data.kind.unsaid` | `` The name {column} doesn't say. A wrong answer makes every return wrong. `` | `` Le nom {column} ne le dit pas. Une mauvaise réponse fausse tous les rendements. `` |
| draft | `wizard.data.kind.no_report` | `` The client report needs an outcome in money, so it isn't available for a count yet. The dashboard is. ``<br>Under "A count, such as orders", once it is chosen. | `` Le rapport client exige que le résultat soit un montant : il n'est donc pas encore disponible pour une quantité. Le tableau de bord, lui, l'est. `` |
| draft | `wizard.data.currency` | `` Which currency are the amounts in? ``<br>A field's label. | `` Dans quelle devise sont les montants ? `` |
| draft | `wizard.data.currency.what` | `` Reports show it beside each amount. Nothing is converted. `` | `` Les rapports l'affichent à côté de chaque montant. Rien n'est converti. `` |
| draft | `wizard.data.currency.choose` | `` Choose a currency `` | `` Choisir une devise `` |
| draft | `wizard.data.currency.other` | `` Another currency `` | `` Une autre devise `` |
| draft | `wizard.data.currency.code` | `` Its three-letter code, such as {example} `` | `` Son code à trois lettres, comme {example} `` |
| draft | `wizard.data.language` | `` Reports and dashboards will be in {language}. To change that, use the language menu at the top. ``<br>{language}: its own name, as the browser writes it. | `` Les rapports et les tableaux de bord seront en {language}. Pour changer, utilisez le menu de langue en haut de la page. `` |
| draft | `wizard.data.folder` | `` Saves to {folder} `` | `` Dossier : {folder} `` |
| draft | `wizard.data.save` | `` Save and check the data `` | `` Enregistrer et contrôler `` |
| draft | `wizard.data.exists` | `` This folder already has a setup. `` | `` Ce dossier contient déjà une configuration. `` |
| draft | `wizard.data.exists.files` | `` Saving replaces these files, with any setting changed in them by hand: ``<br>Above a list of files. | `` L'enregistrement remplace ces fichiers, y compris les réglages modifiés à la main : `` |
| draft | `wizard.data.replace` | `` Replace them `` | `` Les remplacer `` |
| draft | `wizard.data.go_back` | `` Go back `` | `` Revenir en arrière `` |
| draft | `wizard.data.wrong.role` | `` Choose a role for {column}. "Don't use" is one. `` | `` Choisissez un rôle pour {column}. « Ne pas utiliser » en est un. `` |
| draft | `wizard.data.wrong.date` | `` Choose which column is the date. `` | `` Choisissez la colonne de la date. `` |
| draft | `wizard.data.wrong.outcome` | `` Choose which column is the outcome. `` | `` Choisissez la colonne du résultat. `` |
| draft | `wizard.data.wrong.channel` | `` Choose Media spend for at least one column. `` | `` Choisissez « Dépenses média » pour au moins une colonne. `` |
| draft | `wizard.data.wrong.two` | `` Only one column can be the {role, select, date {date} outcome {outcome} geo {region} other {population}}: {one} or {two}? `` | `` Une seule colonne peut être {role, select, date {la date} outcome {le résultat} geo {la région} other {la population}} : {one} ou {two} ? `` |
| draft | `wizard.data.wrong.name` | `` Give this channel a name. `` | `` Donnez un nom à ce canal. `` |
| draft | `wizard.data.wrong.same` | `` {one} and {two} are both called {name}. Give each channel its own name. `` | `` {one} et {two} s'appellent toutes les deux {name}. Donnez un nom différent à chaque canal. `` |
| draft | `wizard.data.wrong.taken` | `` {name} is already a control. Give this channel another name, for example {new}. `` | `` {name} est déjà une variable de contrôle. Donnez un autre nom à ce canal, par exemple {new}. `` |
| draft | `wizard.data.wrong.population` | `` Meridian needs the name {name} for itself. Choose Population for this column, or rename it in the file. `` | `` Meridian a besoin du nom {name}. Choisissez « Population » pour cette colonne, ou renommez-la dans le fichier. `` |
| draft | `wizard.data.wrong.kind` | `` Choose money or a count. `` | `` Choisissez un montant ou une quantité. `` |
| draft | `wizard.data.wrong.currency` | `` Choose a currency. `` | `` Choisissez une devise. `` |
| draft | `wizard.data.wrong.code` | `` Write its three-letter code, such as {example}. `` | `` Saisissez son code à trois lettres, comme {example}. `` |
| draft | `wizard.refused.xlsx` | `` {file} is an Excel workbook, and this page reads CSV. In Excel, open the sheet with the weekly data, choose File > Save As > CSV UTF-8, and choose that file here. `` | `` {file} est un classeur Excel, et cette page lit du CSV. Dans Excel, ouvrez la feuille des données hebdomadaires, choisissez Fichier > Enregistrer sous > CSV UTF-8, puis choisissez ce fichier ici. `` |
| draft | `wizard.refused.csv` | `` {file} isn't a CSV file. Save the data as CSV and choose that file. `` | `` {file} n'est pas un fichier CSV. Enregistrez les données en CSV et choisissez ce fichier. `` |
| draft | `wizard.refused.name` | `` A file can't be kept under the name {file}. Rename it, for example to weekly.csv, and choose it again. `` | `` Un fichier ne peut pas être conservé sous le nom {file}. Renommez-le, par exemple en weekly.csv, puis choisissez-le à nouveau. `` |
| draft | `wizard.refused.big` | `` {file} is {size} MB, and this page takes files up to {limit} MB. A file with one row per week, or per week and region, is far smaller: add it up by week first. `` | `` {file} pèse {size} Mo, et cette page accepte des fichiers jusqu'à {limit} Mo. Un fichier avec une ligne par semaine, ou par semaine et par région, est bien plus petit : agrégez d'abord les données par semaine. `` |
| draft | `wizard.refused.empty` | `` {file} is empty. Check the export that made it, then choose it again. `` | `` {file} est vide. Vérifiez l'export qui l'a créé, puis choisissez-le à nouveau. `` |
| draft | `wizard.refused.cut` | `` Only part of {file} arrived, so nothing was kept. Choose it again. `` | `` Seule une partie de {file} est arrivée : rien n'a été conservé. Choisissez-le à nouveau. `` |
| draft | `wizard.refused.copy` | `` The copy of {file} came out different from the file, so it wasn't kept. Check this disk's free space, then choose the file again. `` | `` La copie de {file} est différente du fichier : elle n'a pas été conservée. Vérifiez l'espace libre du disque, puis choisissez à nouveau le fichier. `` |
| draft | `wizard.refused.text` | `` The text in {file} couldn't be read. In Excel, save it as CSV UTF-8, then choose it again. `` | `` Le texte de {file} n'a pas pu être lu. Dans Excel, enregistrez-le en CSV UTF-8, puis choisissez-le à nouveau. `` |
| draft | `wizard.refused.title` | `` This file reads as a single column. Its first line must hold the column names: delete any title above them, then choose the file again. `` | `` Ce fichier se lit comme une seule colonne. Sa première ligne doit contenir les noms des colonnes : supprimez tout titre placé au-dessus, puis choisissez à nouveau le fichier. `` |
| draft | `wizard.refused.rows` | `` {file} has column names and no rows under them. Choose the file with the weekly figures. `` | `` {file} contient des noms de colonnes, mais aucune ligne en dessous. Choisissez le fichier des chiffres hebdomadaires. `` |
| draft | `wizard.refused.quote` | `` A quotation mark in {file} is never closed, so the rows after it can't be read. Close it or remove it, or save the file as CSV again. `` | `` Un guillemet n'est jamais fermé dans {file} : les lignes suivantes ne peuvent pas être lues. Fermez-le ou supprimez-le, ou enregistrez à nouveau le fichier en CSV. `` |
| draft | `wizard.refused.twice` | `` {n} columns are called {column}. Rename one or remove it. `` | `` {n} colonnes s'appellent {column}. Renommez-en une ou supprimez-la. `` |
| draft | `wizard.refused.gap` | `` Row {row} is empty, with more data below it, so a week may be missing. Fill it in, or delete it if nothing is missing. `` | `` La ligne {row} est vide, avec d'autres données en dessous : une semaine manque peut-être. Remplissez-la, ou supprimez-la si rien ne manque. `` |
| draft | `wizard.refused.cells` | `` Row {row} has more cells than there are columns.{separator, select, comma { A comma inside a number does this: 5,564.17 is read as 5 and 564.17. Write the numbers without thousands separators.} other {}} ``<br>{separator}: what stands between the columns. | `` La ligne {row} a plus de cellules qu'il n'y a de colonnes.{separator, select, comma { Une virgule dans un nombre en est souvent la cause : 5,564.17 est lu comme 5 et 564.17. Écrivez les nombres sans séparateur de milliers.} other {}} `` |
| draft | `wizard.refused.number` | `` {column} has {value} on row {row}, which isn't a plain number. Write the numbers like 1234.50, with no thousands separator, currency or percent sign, and a yes or no as 1 or 0. `` | `` {column} contient {value} à la ligne {row}, ce qui n'est pas un nombre simple. Écrivez les nombres comme 1234.50, sans séparateur de milliers, ni symbole de devise ou de pourcentage, et un oui ou un non par 1 ou 0. `` |
| draft | `wizard.refused.na` | `` {column} has {value} on row {row}, which can mean none or not known. Write 0 if there was none, or the real figure. `` | `` {column} contient {value} à la ligne {row}, ce qui peut vouloir dire « aucun » ou « inconnu ». Écrivez 0 s'il n'y en a pas eu, ou le vrai chiffre. `` |
| draft | `wizard.refused.nodate` | `` {column} is empty on row {row}. Write the week's first day there, or delete the row. `` | `` {column} est vide à la ligne {row}. Indiquez-y le premier jour de la semaine, ou supprimez la ligne. `` |
| draft | `wizard.refused.region` | `` {column} is empty on row {row}. Write the region there, or delete the row if it is a total. `` | `` {column} est vide à la ligne {row}. Indiquez-y la région, ou supprimez la ligne s'il s'agit d'un total. `` |
| draft | `wizard.refused.dates` | `` Write the dates as {right}, not {given}. In Excel, select the date column, choose Format Cells > Custom and enter yyyy-mm-dd, then save the file again. `` | `` Écrivez les dates sous la forme {right}, et non {given}. Dans Excel, sélectionnez la colonne des dates, choisissez Format de cellule > Personnalisée et saisissez aaaa-mm-jj, puis enregistrez à nouveau le fichier. `` |
| draft | `wizard.refused.gone` | `` {file} is no longer in {folder}. Put it back, or choose it again. `` | `` {file} n'est plus dans {folder}. Remettez-le en place, ou choisissez-le à nouveau. `` |
| draft | `wizard.refused.locked` | `` {file} can't be opened. Close it in Excel or any other program, then try again. `` | `` {file} ne peut pas être ouvert. Fermez-le dans Excel ou dans tout autre programme, puis réessayez. `` |
| draft | `wizard.refused.folder` | `` Nothing could be saved in {folder}: this account can't write there, or the disk is full. To use another folder, stop the wizard and run {command}. `` | `` Rien n'a pu être enregistré dans {folder} : ce compte ne peut pas y écrire, ou le disque est plein. Pour utiliser un autre dossier, arrêtez l'assistant de configuration et exécutez {command}. `` |
| draft | `wizard.refused.folder.command` | `` rapid-mmm wizard --out FOLDER ``<br>A command; only the word in capitals is translated. | `` rapid-mmm wizard --out DOSSIER `` |
| draft | `wizard.refused.json` | `` {file} in this folder can't be read, so nothing was changed. Correct it or move it, then save again. `` | `` {file}, dans ce dossier, ne peut pas être lu : rien n'a été modifié. Corrigez-le ou déplacez-le, puis enregistrez à nouveau. `` |
| draft | `wizard.refused.own` | `` {file} is a file this setup writes, and saving would replace it. Choose your original data file. `` | `` {file} est un fichier écrit par cette configuration, et l'enregistrement le remplacerait. Choisissez votre fichier de données d'origine. `` |
| draft | `wizard.check.title` | `` Your data, checked ``<br>Until there is a verdict, the heading is the step's name. | `` Vos données, contrôlées `` |
| draft | `wizard.check.running` | `` Checking your data. With many channels this can take a few minutes. `` | `` Contrôle de vos données en cours. Avec beaucoup de canaux, cela peut prendre quelques minutes. `` |
| draft | `wizard.check.ready` | `` Ready ``<br>The data are. | `` Prêtes `` |
| draft | `wizard.check.caution` | `` Ready with caution `` | `` Prêtes, avec prudence `` |
| draft | `wizard.check.not_ready` | `` Not ready `` | `` Pas prêtes `` |
| draft | `wizard.check.failed` | `` This file couldn't be checked `` | `` Ce fichier n'a pas pu être contrôlé `` |
| draft | `wizard.check.ready.told` | `` The data are ready to model: no check found a problem. `` | `` Les données sont prêtes à être modélisées : aucun contrôle n'a trouvé de problème. `` |
| draft | `wizard.check.caution.told` | `` The data can be modelled with caution: {n, plural, one {1 finding} other {# findings}} to weigh, none blocking. `` | `` Les données peuvent être modélisées avec prudence : {n, plural, one {1 point à examiner, non bloquant} other {# points à examiner, aucun bloquant}}. `` |
| draft | `wizard.check.caution.clean` | `` Nothing in the file needs correcting. The caution is about what a file can't show: which brand measures your marketing aims to move. ``<br>When only the readiness questionnaire is missing. | `` Rien à corriger dans le fichier. La prudence porte sur ce qu'un fichier ne peut pas montrer : les indicateurs de marque que votre marketing cherche à faire évoluer. `` |
| draft | `wizard.check.not_ready.told` | `` The data are not ready to model: {n, plural, one {1 blocking finding} other {# blocking findings}} to fix first{weigh, plural, =0 {} other {, and # to weigh}}. `` | `` Les données ne sont pas prêtes à être modélisées : {n, plural, one {1 point bloquant} other {# points bloquants}} à corriger d'abord{weigh, plural, =0 {} other {, et # à examiner}}. `` |
| draft | `wizard.check.wont` | `` The engines won't fit this file as it is. Correct it, then check it again. `` | `` En l'état, aucun moteur n'ajustera de modèle sur ce fichier. Corrigez-le, puis relancez le contrôle. `` |
| draft | `wizard.check.choose_corrected` | `` Choose the corrected file `` | `` Choisir le fichier corrigé `` |
| draft | `wizard.check.correct_it` | `` Correct {file} and save it. ``<br>For a file named in the terminal. | `` Corrigez {file} et enregistrez-le. `` |
| draft | `wizard.check.anyway` | `` Continue anyway `` | `` Continuer quand même `` |
| draft | `wizard.check.weeks` | `` Weeks `` | `` Semaines `` |
| draft | `wizard.check.regions` | `` Regions `` | `` Régions `` |
| draft | `wizard.check.channels` | `` Channels `` | `` Canaux `` |
| draft | `wizard.check.findings` | `` Findings `` | `` Points relevés `` |
| draft | `wizard.check.national` | `` National: no region column ``<br>In place of the number of regions. | `` National : aucune colonne de région `` |
| draft | `wizard.check.fix_first` | `` Fix first `` | `` À corriger d'abord `` |
| draft | `wizard.check.weigh` | `` Weigh `` | `` À examiner `` |
| draft | `wizard.check.passed` | `` Passed ``<br>The checks that found nothing. | `` Réussis `` |
| draft | `wizard.check.not_checked` | `` Not checked `` | `` Non effectués `` |
| draft | `wizard.check.looks_for` | `` What each check looks for ``<br>A link; the French says that the page is in English. | `` Ce que vérifie chaque contrôle (page en anglais) `` |
| draft | `wizard.check.not_installed` | `` The data check isn't installed: it needs numpy and pandas. Run this {windows, select, yes {in PowerShell} other {in a terminal}}, then check again: ``<br>Above a command. | `` Le contrôle des données n'est pas installé : il a besoin de numpy et de pandas. Exécutez ceci {windows, select, yes {dans PowerShell} other {dans un terminal}}, puis relancez le contrôle : `` |
| draft | `wizard.check.after_fix` | `` The other checks run once the file is corrected. `` | `` Les autres contrôles se feront une fois le fichier corrigé. `` |
| draft | `wizard.check.questionnaire` | `` What only you know about the business, such as the brand measures your marketing aims to move. This page doesn't ask yet. `` | `` Ce que vous seul savez de l'entreprise, comme les indicateurs de marque que votre marketing cherche à faire évoluer. Cette page ne le demande pas encore. `` |
| draft | `wizard.check.questionnaire.how` | `` How to add it by hand ``<br>A link; the French says that the page is in English. | `` Comment l'ajouter à la main (page en anglais) `` |
| draft | `wizard.finding.list` | `` {a}, {b} ``<br>Two entries of a list whose entries can hold a comma in French. | `` {a} ; {b} `` |
| draft | `wizard.finding.more` | `` and {n} more ``<br>At the end of a list that is cut short. | `` et {n, plural, one {1 autre} other {{n} autres}} `` |
| draft | `wizard.finding.dates` | `` Every date is a week apart. `` | `` Toutes les dates sont espacées d'une semaine. `` |
| draft | `wizard.finding.dates.gap` | `` {n, plural, one {1 week is} other {# weeks are}} missing{by_region, select, yes { from every region} other {}}. The {n, plural, one {gap} other {first gap}} is between {from} and {to}. Add {n, plural, one {that week with its} other {those weeks with their}} real sales and spend. `` | `` Il manque {n, plural, one {1 semaine} other {# semaines}}{by_region, select, yes { dans toutes les régions} other {}}. {n, plural, one {L'interruption} other {La première interruption}} se situe entre le {from} et le {to}. Ajoutez {n, plural, one {cette semaine avec ses ventes et ses dépenses réelles} other {ces semaines avec leurs ventes et leurs dépenses réelles}}. `` |
| draft | `wizard.finding.dates.day` | `` {date} (row {row}) is a {day}, and the file's other weeks start on a {usual}. Write {write} if that is the week it holds. ``<br>{day} and {usual} are days of the week. | `` Le {date} (ligne {row}) est un {day}, et les autres semaines du fichier commencent un {usual}. Écrivez {write} si c'est bien cette semaine-là. `` |
| draft | `wizard.finding.dates.steps` | `` The dates are {steps} {n, plural, one {day} other {days}} apart, and the engines need one row for every week. If the file is daily, add it up by week first. ``<br>{steps} is one number or several, such as 1 or 3. | `` Les dates sont espacées de {steps} {n, plural, one {jour} other {jours}}, et les moteurs ont besoin d'une ligne par semaine. Si le fichier est quotidien, agrégez d'abord les données par semaine. `` |
| draft | `wizard.finding.rows.one` | `` {n, plural, one {1 week is} other {# weeks are}} missing in {region}: {weeks}. Every region needs a row for every week. `` | `` Il manque {n, plural, one {1 semaine} other {# semaines}} pour {region} : {weeks}. Chaque région doit avoir une ligne par semaine. `` |
| draft | `wizard.finding.rows.several` | `` {n} weeks are missing in {regions} regions: {where}. Every region needs a row for every week. `` | `` Il manque {n} semaines dans {regions} régions : {where}. Chaque région doit avoir une ligne par semaine. `` |
| draft | `wizard.finding.rows.region` | `` {region} ({week}{n, plural, =0 {} other { and # more}}) ``<br>The first week that a region has no row for, and how many more there are. | `` {region} ({week}{n, plural, =0 {} one { et 1 autre} other { et # autres}}) `` |
| draft | `wizard.finding.rows.misdated` | `` Correct the date above first: these may go with it. ``<br>After the missing weeks, when a week is dated on another day. | `` Corrigez d'abord la date ci-dessus : le reste peut se régler du même coup. `` |
| draft | `wizard.finding.rows.late` | `` If {region} opened on {week}, leave it out, or start the file that week for every region. Don't add earlier weeks with zero sales: a model would credit the launch to the spend that started with it. `` | `` Si {region} a ouvert le {week}, excluez-la, ou faites commencer le fichier cette semaine-là pour toutes les régions. N'ajoutez pas de semaines antérieures avec des ventes nulles : un modèle attribuerait le lancement aux dépenses commencées en même temps. `` |
| draft | `wizard.finding.rows.late.several` | `` If these regions opened partway through ({regions}), leave them out, or start the file on {week} for every region. Don't add earlier weeks with zero sales: a model would credit the launch to the spend that started with it. `` | `` Si ces régions ont ouvert en cours de période ({regions}), excluez-les, ou faites commencer le fichier le {week} pour toutes les régions. N'ajoutez pas de semaines antérieures avec des ventes nulles : un modèle attribuerait le lancement aux dépenses commencées en même temps. `` |
| draft | `wizard.finding.rows.by_region` | `` Every region has the same weeks. `` | `` Toutes les régions ont les mêmes semaines. `` |
| draft | `wizard.finding.rows.all` | `` Every week is there. `` | `` Toutes les semaines sont là. `` |
| draft | `wizard.finding.repeats` | `` {n, plural, one {1 row repeats a week its} other {{rows} rows repeat a week their}} region already has, for example {week}. Keep one row, and add the spend up if it was split. `` | `` {n, plural, one {1 ligne répète une semaine que sa} other {{rows} lignes répètent une semaine que leur}} région a déjà, par exemple {week}. Gardez une seule ligne, en additionnant les dépenses si elles étaient réparties. `` |
| draft | `wizard.finding.repeats.no_region` | `` {n, plural, one {1 row repeats} other {{rows} rows repeat}} a week already in the file, for example {week}. If the file has one row per week and region, go back and set the region column. `` | `` {n, plural, one {1 ligne répète} other {{rows} lignes répètent}} une semaine déjà présente dans le fichier, par exemple {week}. Si le fichier compte une ligne par semaine et par région, revenez en arrière et indiquez la colonne de la région. `` |
| draft | `wizard.finding.repeats.none` | `` No region has the same week twice. `` | `` Aucune région n'a deux fois la même semaine. `` |
| draft | `wizard.finding.repeats.none.national` | `` No repeated weeks. `` | `` Aucune semaine répétée. `` |
| draft | `wizard.finding.cell.negative` | `` {column} has a negative amount, {value}, on row {row}. Put the week's real spend there, or 0 if there was none. `` | `` {column} contient un montant négatif, {value}, à la ligne {row}. Indiquez les dépenses réelles de la semaine, ou 0 s'il n'y en a pas eu. `` |
| draft | `wizard.finding.cell.negative_outcome` | `` {column} is below zero on row {row}: {value}. Take returns off the week they were sold in. `` | `` {column} est inférieur à zéro à la ligne {row} : {value}. Déduisez les retours de la semaine où les produits ont été vendus. `` |
| draft | `wizard.finding.cell.zero` | `` {column} is zero on row {row}. The models need it above zero every week. If the region wasn't trading yet, leave it out, or start the file when every region was. `` | `` {column} est nul à la ligne {row}. Les modèles ont besoin d'une valeur supérieure à zéro chaque semaine. Si la région n'était pas encore active, excluez-la, ou faites commencer le fichier quand toutes l'étaient. `` |
| draft | `wizard.finding.cell.empty_spend` | `` {column} has an empty cell on row {row}. Fill it in, with 0 if nothing was spent. `` | `` {column} contient une cellule vide à la ligne {row}. Remplissez-la, avec 0 si rien n'a été dépensé. `` |
| draft | `wizard.finding.cell.empty` | `` {column} has an empty cell on row {row}. Fill in the week's figure. `` | `` {column} contient une cellule vide à la ligne {row}. Indiquez le chiffre de la semaine. `` |
| draft | `wizard.finding.cell.na` | `` {column} has {value} on row {row}, which can mean none or not known. Write 0 if there was none, or the real figure. ``<br>{value} is NA, #N/A or null, as the file has it. | `` {column} contient {value} à la ligne {row}, ce qui peut vouloir dire « aucun » ou « inconnu ». Écrivez 0 s'il n'y en a pas eu, ou le vrai chiffre. `` |
| draft | `wizard.finding.cell.more` | `` {n, plural, one {1 more row has} other {{rows} more rows have}} the same problem. `` | `` {n, plural, one {1 autre ligne a} other {{rows} autres lignes ont}} le même problème. `` |
| draft | `wizard.finding.cells` | `` No cell is empty, no spend is negative, and {outcome} is above zero every week. `` | `` Aucune cellule n'est vide, aucune dépense n'est négative, et {outcome} est supérieur à zéro chaque semaine. `` |
| draft | `wizard.finding.competitor` | `` Named as a competitor's, but set as your own media: {columns}. A model would credit your sales to spend that isn't yours, and a budget plan could move money into it. Make {n, plural, one {it a control} other {them controls}} instead, unless the name means something else. `` | `` {n, plural, one {Nommée comme celle d'un concurrent, mais déclarée comme un de vos médias} other {Nommées comme celles d'un concurrent, mais déclarées comme vos médias}} : {columns}. Un modèle attribuerait vos ventes à des dépenses qui ne sont pas les vôtres, et un plan de budget pourrait y placer de l'argent. Faites-en plutôt {n, plural, one {une variable de contrôle} other {des variables de contrôle}}, sauf si le nom veut dire autre chose. `` |
| draft | `wizard.finding.monthly` | `` {columns} only {n, plural, one {changes} other {change}} once a month: monthly data spread over weeks. If that is how {n, plural, one {it is} other {they are}} measured, nothing needs changing. `` | `` {columns} ne {n, plural, one {change} other {changent}} qu'une fois par mois : des données mensuelles réparties sur des semaines. Si elles sont mesurées ainsi, rien n'est à modifier. `` |
| draft | `wizard.finding.monthly.none` | `` No column looks monthly. `` | `` Aucune colonne ne semble mensuelle. `` |
| draft | `wizard.finding.history.too_short` | `` {n, plural, one {1 week} other {# weeks}} of history: too short (under a year): seasonality can't be told from media. `` | `` {n, plural, one {1 semaine} other {# semaines}} d'historique : trop court (moins d'un an), la saisonnalité ne peut pas être distinguée de l'effet des médias. `` |
| draft | `wizard.finding.history.short` | `` {n} weeks of history: usable but short (under two years): one year of seasonality to learn from. `` | `` {n} semaines d'historique : utilisable mais court (moins de deux ans), avec une seule année de saisonnalité à apprendre. `` |
| draft | `wizard.finding.history.good` | `` {n} weeks of history: recommended (two years or more). `` | `` {n} semaines d'historique : recommandé (deux ans ou plus). `` |
| draft | `wizard.finding.history.ideal` | `` {n} weeks of history: ideal (three years or more). `` | `` {n} semaines d'historique : idéal (trois ans ou plus). `` |
| draft | `wizard.finding.currency` | `` Money is in {currency}. `` | `` Les montants sont en {currency}. `` |
| draft | `wizard.finding.currency.none` | `` No currency is set, so reports would show dollars. Go back and choose one. `` | `` Aucune devise n'est indiquée : les rapports afficheraient des dollars. Revenez en arrière et choisissez-en une. `` |
| draft | `wizard.finding.no_spend` | `` {channels} never {n, plural, one {spends} other {spend}}. Go back and set {n, plural, one {its column} other {their columns}} to "Don't use". `` | `` {channels} {n, plural, one {n'a} other {n'ont}} aucune dépense. Revenez en arrière et choisissez « Ne pas utiliser » pour {n, plural, one {sa colonne} other {leurs colonnes}}. `` |
| draft | `wizard.finding.dark` | `` Long dark runs: {channels} (26+ weeks). A channel that starts, stops or pauses for half a year is measured on part of the history only. `` | `` Longues périodes sans dépenses : {channels} (26 semaines ou plus). Un canal qui démarre, s'arrête ou s'interrompt pendant six mois n'est mesuré que sur une partie de l'historique. `` |
| draft | `wizard.finding.dark.channel` | `` {channel} spends nothing for {n} weeks in a row `` | `` {channel}, {n} semaines d'affilée `` |
| draft | `wizard.finding.dark.none` | `` No channel is dark for 26 weeks in a row. `` | `` Aucun canal ne reste 26 semaines d'affilée sans dépenses. `` |
| draft | `wizard.finding.spike` | `` {column} has {value}{by_region, select, yes { in {region}} other {}} on {date} (row {row}), more than all its other weeks{by_region, select, yes { there} other {}} put together `` | `` {column} contient {value}{by_region, select, yes { pour {region}} other {}} le {date} (ligne {row}), plus que toutes ses autres semaines{by_region, select, yes { dans cette région} other {}} `` |
| draft | `wizard.finding.spike.spend` | `` {weeks}. {n, plural, one {That is usually a typing or units mistake: correct it.} other {These are usually typing or units mistakes: correct them.}} `` | `` {weeks}. {n, plural, one {C'est en général une erreur de saisie ou d'unité : corrigez-la.} other {Ce sont en général des erreurs de saisie ou d'unité : corrigez-les.}} `` |
| draft | `wizard.finding.spike.spend.none` | `` No week of a channel's spend is more than all its other weeks put together. `` | `` Aucune semaine de dépenses d'un canal ne dépasse le total de ses autres semaines. `` |
| draft | `wizard.finding.spike.outcome` | `` {weeks}. {n, plural, one {Correct it. If it is real, start the data after that week, or end it before.} other {Correct them. If they are real, start the data after those weeks, or end it before.}} `` | `` {weeks}. {n, plural, one {Corrigez ce chiffre. S'il est réel, faites commencer les données après cette semaine, ou terminez-les avant.} other {Corrigez ces chiffres. S'ils sont réels, faites commencer les données après ces semaines, ou terminez-les avant.}} `` |
| draft | `wizard.finding.spike.outcome.none` | `` No week of {outcome} is more than all the others put together. `` | `` Aucune semaine de {outcome} ne dépasse le total de toutes les autres. `` |
| draft | `wizard.finding.high` | `` Spend far above its own history: {weeks}. Check for a typing mistake; if it's real, nothing needs changing. `` | `` Dépenses très au-dessus de leur historique : {weeks}. Vérifiez s'il s'agit d'une erreur de saisie ; si le chiffre est réel, rien n'est à modifier. `` |
| draft | `wizard.finding.high.week` | `` {column} {value}{by_region, select, yes { in {region}} other {}} on {date} (row {row}), {times} times its usual high `` | `` {column}, {value}{by_region, select, yes { pour {region}} other {}} le {date} (ligne {row}), {times} fois son niveau haut habituel `` |
| draft | `wizard.finding.high.none` | `` No week of spend is far above its own history. `` | `` Aucune semaine de dépenses n'est très au-dessus de son historique. `` |
| draft | `wizard.finding.far` | `` Weeks far from the ones around them: {weeks}. Check them against the business's records. `` | `` Semaines très éloignées de leurs voisines : {weeks}. Comparez-les aux données de l'entreprise. `` |
| draft | `wizard.finding.far.week` | `` {column} {value} on {date} (row {row}), {times} times the weeks around it `` | `` {column}, {value} le {date} (ligne {row}), {times} fois les semaines voisines `` |
| draft | `wizard.finding.far.short` | `` With under two years of data, a yearly peak can't be told from a mistake. `` | `` Avec moins de deux ans de données, un pic annuel ne peut pas être distingué d'une erreur. `` |
| draft | `wizard.finding.far.none` | `` No week of {outcome} is far from the ones around it. `` | `` Aucune semaine de {outcome} n'est très éloignée de ses voisines. `` |
| draft | `wizard.finding.pause` | `` Zero spend inside a channel that is otherwise nearly always on: {pauses}. If the figures are missing, fill them in; if it was a pause or a test, nothing needs changing. `` | `` Dépenses nulles dans un canal presque toujours actif : {pauses}. Si les chiffres manquent, indiquez-les ; s'il s'agissait d'une pause ou d'un test, rien n'est à modifier. `` |
| draft | `wizard.finding.pause.channel` | `` {channel}{by_region, select, yes { in {region}} other {}}, {n} weeks from {date} `` | `` {channel}{by_region, select, yes { pour {region}} other {}}, {n} semaines à partir du {date} `` |
| draft | `wizard.finding.pause.none` | `` No channel that is nearly always on has a pause of 4 weeks or more that is over twice as long as its others. `` | `` Aucun canal presque toujours actif n'a de pause de 4 semaines ou plus qui dépasse le double de ses autres pauses. `` |
| draft | `wizard.finding.starts` | `` {channel} starts abruptly on {date}, after {n} weeks with no spend. If it ran before then, add the missing spend; if it was new, its return rests on the weeks since. `` | `` {channel} démarre brusquement le {date}, après {n} semaines sans dépenses. S'il était déjà actif, ajoutez les dépenses manquantes ; s'il était nouveau, son rendement repose sur les semaines écoulées depuis. `` |
| draft | `wizard.finding.stops` | `` {channel} stops abruptly after {date}, with {n} weeks of no spend to the end of the file. If it kept running, add the missing spend; if it stopped, nothing needs changing. `` | `` {channel} s'arrête brusquement après le {date}, avec {n} semaines sans dépenses jusqu'à la fin du fichier. S'il a continué, ajoutez les dépenses manquantes ; s'il s'est arrêté, rien n'est à modifier. `` |
| draft | `wizard.finding.starts.none` | `` No channel starts or stops abruptly. `` | `` Aucun canal ne démarre ou ne s'arrête brusquement. `` |
| draft | `wizard.finding.units.count` | `` Units: {outcome} adds up to {times} for every 1 of media spend. Check whether {outcome} is money rather than a count. `` | `` Unités : {outcome} atteint au total {times} pour 1 de dépenses média. Vérifiez si {outcome} est un montant plutôt qu'une quantité. `` |
| draft | `wizard.finding.units.less` | `` Units: {outcome} adds up to {total} and media spend to {media}, so the outcome is less than the spend. {money, select, yes {Check that both are in the same units, and that {outcome} is money rather than a count.} other {If {outcome} is money, check that both are in the same units. If it is a count, nothing needs changing.}} `` | `` Unités : {outcome} atteint au total {total} et les dépenses média {media} : le résultat est donc inférieur aux dépenses. {money, select, yes {Vérifiez que les deux sont dans la même unité, et que {outcome} est un montant plutôt qu'une quantité.} other {Si {outcome} est un montant, vérifiez que les deux sont dans la même unité. Si c'est une quantité, rien n'est à modifier.}} `` |
| draft | `wizard.finding.units.more` | `` Units: {outcome} is {times} times the media spend. Check whether spend is in thousands, or holds clicks or impressions. `` | `` Unités : {outcome} représente {times} fois les dépenses média. Vérifiez si les dépenses sont en milliers, ou s'il s'agit de clics ou d'impressions. `` |
| draft | `wizard.finding.units.fit` | `` {outcome} and media spend are of sizes that fit together. `` | `` Les montants de {outcome} et des dépenses média sont cohérents entre eux. `` |
| draft | `wizard.finding.unusual` | `` {n, plural, one {1 unusual event} other {# unusual events}} that the known drivers don't explain: {events}. Check {n, plural, one {it} other {each}} against the business's records, and correct it if it is a mistake. If it was a one-off, hb, PyMC-Marketing and Meridian can leave those weeks out of the fit: list them under {setting} in their configs. `` | `` {n, plural, one {1 événement inhabituel} other {# événements inhabituels}} que les facteurs connus n'expliquent pas : {events}. {n, plural, one {Comparez-le} other {Comparez chacun}} aux données de l'entreprise, et corrigez-le s'il s'agit d'une erreur. S'il était ponctuel, hb, PyMC-Marketing et Meridian peuvent exclure ces semaines de l'ajustement : indiquez-les sous {setting} dans leurs fichiers de configuration. `` |
| draft | `wizard.finding.unusual.event` | `` {region} {from}{n, plural, one {} other { to {to}}} ({direction, select, high {high, } other {low, }}{size}%) `` | `` {region}, {n, plural, one {le {from}} other {du {from} au {to}}} ({direction, select, high {haut} other {bas}}, {size} %) `` |
| draft | `wizard.finding.unusual.none` | `` No region has an unusual week that the known drivers don't explain. `` | `` Aucune région n'a de semaine inhabituelle que les facteurs connus n'expliquent pas. `` |
| draft | `wizard.finding.unusual.one_series` | `` There is no other region to compare a week with, so each week is compared with the ones around it. `` | `` Il n'y a pas d'autre région à laquelle comparer une semaine : chaque semaine est donc comparée à ses voisines. `` |
| draft | `wizard.finding.levels` | `` Too few spend levels to learn a response curve: {channels} (needs 4 levels spanning 2x). Its curve shape will come from the prior; set a prior on it or vary its spend. `` | `` Trop peu de niveaux de dépenses pour apprendre une courbe de réponse : {channels}. Il en faut 4, dans un rapport de 1 à 2. La forme de la courbe viendra de l'a priori ; définissez-en un, ou faites varier les dépenses. `` |
| draft | `wizard.finding.levels.channel` | `` {channel} ({n, plural, one {1 level} other {# levels}} spanning {range}x) `` | `` {channel} ({n, plural, one {1 niveau} other {# niveaux}}, dans un rapport de 1 à {range}) `` |
| draft | `wizard.finding.levels.enough` | `` Every channel runs at 4 or more spend levels spanning 2x or more. `` | `` Chaque canal a au moins 4 niveaux de dépenses, dans un rapport de 1 à 2 ou plus. `` |
| draft | `wizard.finding.rare` | `` Rarely on air: {channels} (under 10%). Its effect rests on a handful of weeks. `` | `` Rarement diffusé : {channels} (moins de 10 %). Son effet ne repose que sur quelques semaines. `` |
| draft | `wizard.finding.rare.channel` | `` {channel} in {share}% of weeks `` | `` {channel}, {share} % des semaines `` |
| draft | `wizard.finding.rare.none` | `` Every channel is on air in 10% of weeks or more. `` | `` Chaque canal est diffusé au moins 10 % des semaines. `` |
| draft | `wizard.finding.flat` | `` Little week-to-week variation{by_region, select, yes { within regions} other {}} when on air: {channels} (under 0.10). Its effect is learnt from on/off switches only. `` | `` Peu de variation d'une semaine à l'autre{by_region, select, yes { au sein des régions} other {}} pendant la diffusion : {channels} (moins de 0,10). L'effet n'est appris que par les arrêts et les reprises. `` |
| draft | `wizard.finding.flat.channel` | `` {channel} (cv {value}) `` | `` {channel} (cv {value}) `` |
| draft | `wizard.finding.flat.none` | `` Every channel varies within regions while on air. `` | `` Chaque canal varie au sein des régions pendant sa diffusion. `` |
| draft | `wizard.finding.flat.none.national` | `` Every channel varies from week to week while on air. `` | `` Chaque canal varie d'une semaine à l'autre pendant sa diffusion. `` |
| draft | `wizard.finding.flights` | `` Flights run in high-sales weeks: {channels}. A model may credit the flight with sales the season brought. `` | `` Des vagues tombent pendant les semaines de fortes ventes : {channels}. Un modèle peut attribuer à la vague des ventes dues à la saison. `` |
| draft | `wizard.finding.flights.channel` | `` {channel}'s on-air weeks sell {share}% more `` | `` {first, select, yes {{channel}, {share} % de ventes en plus pendant sa diffusion} other {{channel}, {share} % de plus}} `` |
| draft | `wizard.finding.flights.none` | `` No flighted channel runs mainly in high-sales weeks. `` | `` Aucun canal diffusé par vagues ne l'est surtout pendant les semaines de fortes ventes. `` |
| draft | `wizard.finding.vif` | `` Variance inflation over 10{by_region, select, yes { within regions} other {}}: {channels}. The other inputs predict these channels almost exactly. `` | `` Inflation de la variance supérieure à 10{by_region, select, yes { au sein des régions} other {}} : {channels}. Les autres variables prédisent ces canaux presque exactement. `` |
| draft | `wizard.finding.vif.channel` | `` {channel}{value, select, none {} other { ({value})}} `` | `` {channel}{value, select, none {} other { ({value})}} `` |
| draft | `wizard.finding.vif.none` | `` No channel's variance inflation is over 10. `` | `` Aucun canal n'a une inflation de la variance supérieure à 10. `` |
| draft | `wizard.finding.pairs` | `` Pairs the data may not separate: {pairs}. {by_region, select, yes {} other {With one series there are no regions to help tell them apart. }}Options: group them into one channel; set priors on their ratio; or test one of them (a geo test or a go-dark breaks the tie). `` | `` Paires que les données risquent de ne pas séparer : {pairs}. {by_region, select, yes {} other {Avec une seule série, aucune région n'aide à les distinguer. }}Options : les regrouper en un seul canal ; définir des a priori sur leur rapport ; ou tester l'un des deux (un test géographique ou un test d'arrêt permet de trancher). `` |
| draft | `wizard.finding.pairs.pair` | `` {one} and {two} move together (r {within} within regions, {national} nationally{late, select, yes {, after carryover only} other {}}){alike, select, yes {, and the regions add little to tell them apart} other {}} `` | `` {one} et {two} évoluent ensemble (r {within} au sein des régions, {national} au niveau national{late, select, yes {, seulement après rémanence} other {}}){alike, select, yes {, et les régions aident peu à les distinguer} other {}} `` |
| draft | `wizard.finding.pairs.one_series` | `` {one} and {two} move together (r {national}{late, select, yes {, after carryover only} other {}}) `` | `` {one} et {two} évoluent ensemble (r {national}{late, select, yes {, seulement après rémanence} other {}}) `` |
| draft | `wizard.finding.pairs.more` | `` and {n, plural, one {1 more pair} other {# more pairs}} `` | `` et {n, plural, one {1 autre paire} other {# autres paires}} `` |
| draft | `wizard.finding.pairs.none` | `` No pair of channels moves together, raw or after carryover. `` | `` Aucune paire de canaux n'évolue ensemble, avec ou sans rémanence. `` |
| draft | `wizard.finding.redundant` | `` The channels together are close to redundant{by_region, select, yes { within regions} other {}} (condition number {value}, over 30): some mix of channels barely varies, so their split is fragile. `` | `` Pris ensemble, les canaux sont presque redondants{by_region, select, yes { au sein des régions} other {}} (conditionnement de {value}, au-dessus de 30) : une combinaison de canaux varie à peine, et leur répartition est donc fragile. `` |
| draft | `wizard.finding.redundant.none` | `` Condition number {value}: the channels vary independently enough. `` | `` Conditionnement de {value} : les canaux varient assez indépendamment. `` |
| draft | `wizard.finding.demand` | `` Spend that follows demand: {channels}. A model will tend to credit these channels with sales the season brought; check them against an experiment. `` | `` Dépenses qui suivent la demande : {channels}. Un modèle aura tendance à attribuer à ces canaux des ventes dues à la saison ; vérifiez-les par une expérience. `` |
| draft | `wizard.finding.demand.season` | `` {channel} ({share}% of its spend follows the season) `` | `` {channel} ({share} % de ses dépenses suivent la saison) `` |
| draft | `wizard.finding.demand.temperature` | `` {channel} (r {r} with temperature{by_region, select, yes { within regions} other {}}) `` | `` {channel} (r {r} avec la température{by_region, select, yes { au sein des régions} other {}}) `` |
| draft | `wizard.finding.demand.none` | `` No channel's spend mainly follows the season or temperature. `` | `` Aucun canal n'a de dépenses qui suivent surtout la saison ou la température. `` |
| draft | `wizard.finding.mediators` | `` {controls}: media explain this share of {n, plural, one {its} other {their}} {by_region, select, yes {variation within regions} other {week-to-week variation, after allowing for the number of inputs}}. {n, plural, one {It} other {Each}} may sit between media and sales, or may be planned alongside media.{by_region, select, yes {} other { On a single series, a control that moves slowly, such as a price or the economy, can also look this way by chance.}} With it as a control, media's effect through it (brand building, searches media prompted) is credited to the control and media are under-credited; left out, its other causes can bias media up. Options: leave it out and report total effects, keep it and report direct effects only, or model the pathway. `` | `` {controls} : les médias expliquent cette part de {n, plural, one {sa} other {leur}} variation {by_region, select, yes {au sein des régions} other {d'une semaine à l'autre, compte tenu du nombre de variables}}. {n, plural, one {Cette variable} other {Chacune}} se situe peut-être entre les médias et les ventes, ou a été planifiée en même temps que les médias.{by_region, select, yes {} other { Sur une seule série, une variable de contrôle qui évolue lentement, comme un prix ou l'économie, peut aussi donner cette impression par hasard.}} Comme variable de contrôle, elle reçoit l'effet des médias qui passe par elle (construction de la marque, recherches suscitées par les médias), et celui des médias est sous-estimé ; exclue, ses autres causes peuvent le faire surestimer. Options : l'exclure et présenter les effets totaux, la garder et ne présenter que les effets directs, ou modéliser ce lien. `` |
| draft | `wizard.finding.mediators.control` | `` {control} ({share}%) `` | `` {control} ({share} %) `` |
| draft | `wizard.finding.mediators.too_short` | `` Too few weeks for this many channels to tell whether media drive {controls}: decide from what you know of the business. `` | `` Trop peu de semaines pour ce nombre de canaux : impossible de dire si les médias influencent {controls}. Décidez d'après ce que vous savez de l'entreprise. `` |
| draft | `wizard.finding.mediators.none` | `` No control looks like a step between media and sales. `` | `` Aucune variable de contrôle ne semble se situer entre les médias et les ventes. `` |
| draft | `wizard.finding.no_experiments` | `` No experiments are registered. `` | `` Aucune expérience n'est enregistrée. `` |
| draft | `wizard.dashboard.title` | `` Your setup is saved `` | `` Votre configuration est enregistrée `` |
| draft | `wizard.dashboard.own.open` | `` Open your dashboard `` | `` Ouvrir votre tableau de bord `` |
| draft | `wizard.dashboard.own.what` | `` Models fitted so far: {models}. The dashboard says how far to trust each one. ``<br>the engines' names, separated by commas | `` Modèles ajustés jusqu'ici : {models}. Le tableau de bord indique quelle confiance accorder à chacun. `` |
| draft | `wizard.dashboard.example` | `` See what a dashboard looks like `` | `` Voir à quoi ressemble un tableau de bord `` |
| draft | `wizard.dashboard.example.open` | `` Open the example dashboard `` | `` Ouvrir le tableau de bord d'exemple `` |
| draft | `wizard.dashboard.example.what` | `` Business F, a made-up business. These are not your results. `` | `` Business F, une entreprise fictive. Ce ne sont pas vos résultats. `` |
| draft | `wizard.dashboard.preparing` | `` Preparing the dashboard… ``<br>while it is built, on this screen and in its own tab | `` Préparation du tableau de bord… `` |
| draft | `wizard.dashboard.failed` | `` The dashboard couldn't be built. ``<br>the reason follows | `` Le tableau de bord n'a pas pu être créé. `` |
| draft | `wizard.dashboard.fit` | `` To get your own results `` | `` Pour obtenir vos propres résultats `` |
| draft | `wizard.dashboard.fit.one` | `` Run this {windows, select, yes {in PowerShell} other {in a terminal}}. It fits a model on your data. ``<br>one engine is ready; its command follows | `` Exécutez cette commande {windows, select, yes {dans PowerShell} other {dans un terminal}}. Elle ajuste un modèle sur vos données. `` |
| draft | `wizard.dashboard.fit.several` | `` Run these {windows, select, yes {in PowerShell} other {in a terminal}}, one at a time. Each fits a model on your data. ``<br>several are ready; their commands follow | `` Exécutez ces commandes {windows, select, yes {dans PowerShell} other {dans un terminal}}, une à la fois. Chacune ajuste un modèle sur vos données. `` |
| draft | `wizard.dashboard.fit.robyn` | `` {n, plural, one {Robyn can't use the column name {names}. Rename it in your file with only letters, digits and underscores, for example {example}, then choose the file again in step 3.} other {Robyn can't use these column names: {names}. Rename them in your file with only letters, digits and underscores, for example {example}, then choose the file again in step 3.}} ``<br>under Robyn's command | `` {n, plural, one {Robyn ne peut pas utiliser le nom de colonne {names}. Renommez cette colonne dans votre fichier avec uniquement des lettres, des chiffres et des tirets bas, par exemple {example}, puis choisissez à nouveau le fichier à l'étape 3.} other {Robyn ne peut pas utiliser ces noms de colonnes : {names}. Renommez ces colonnes dans votre fichier avec uniquement des lettres, des chiffres et des tirets bas, par exemple {example}, puis choisissez à nouveau le fichier à l'étape 3.}} `` |
| draft | `wizard.dashboard.fit.time` | `` A fit takes roughly 5 to 20 minutes on a file the size of Business F's: 12 regions, 156 weeks and 4 channels. A larger one can take an hour. Keep the terminal open until it ends. `` | `` Un ajustement prend environ 5 à 20 minutes sur un fichier de la taille de celui de Business F : 12 régions, 156 semaines et 4 canaux. Un fichier plus grand peut demander une heure. Laissez le terminal ouvert jusqu'à la fin. `` |
| draft | `wizard.dashboard.fit.then` | `` When a fit is done, run {command} to come back here and open your dashboard. `` | `` Une fois l'ajustement terminé, exécutez {command} pour revenir ici et ouvrir votre tableau de bord. `` |
| draft | `wizard.dashboard.fit.no_holdout` | `` This setup holds back no weeks to test the models on, so no channel can grade above Unclear yet. `` | `` Cette configuration ne réserve aucune semaine pour tester les modèles : aucun canal ne peut donc dépasser « Incertain » pour l'instant. `` |
| draft | `wizard.dashboard.fit.holdout` | `` How to hold weeks back `` | `` Comment réserver des semaines (page en anglais) `` |
| draft | `wizard.dashboard.fit.configs` | `` The configs are in {folder}. `` | `` Les fichiers de configuration sont dans {folder}. `` |
| draft | `wizard.dashboard.fit.no_engine` | `` No engine is ready on this computer yet. The system check has the commands that add one. `` | `` Aucun moteur n'est encore prêt sur cet ordinateur. Le contrôle du système donne les commandes pour en ajouter un. `` |
| draft | `wizard.dashboard.fit.to_system` | `` Back to the system check `` | `` Revenir au contrôle du système `` |
| draft | `wizard.dashboard.fit.not_ready` | `` The engines won't fit this file as it is, so the fit commands aren't shown yet. Correct it first. ``<br>the data check says the file isn't ready | `` En l'état, aucun moteur n'ajustera de modèle sur ce fichier : les commandes d'ajustement ne sont donc pas encore affichées. Corrigez-le d'abord. `` |
| draft | `wizard.dashboard.fit.to_check` | `` Back to the data check `` | `` Revenir au contrôle des données `` |
| draft | `wizard.dashboard.apps` | `` Ask about results in your AI app `` | `` Interroger les résultats dans votre application d'IA `` |
| draft | `wizard.dashboard.apps.connect` | `` To connect {app}, run this {windows, select, yes {in PowerShell} other {in a terminal}}: `` | `` Pour connecter {app}, exécutez ceci {windows, select, yes {dans PowerShell} other {dans un terminal}} : `` |
| draft | `wizard.dashboard.apps.example` | `` Until a model is fitted, the answers are about the example business. This screen then gives the command for your own results. `` | `` Tant qu'aucun modèle n'est ajusté, les réponses portent sur l'entreprise d'exemple. Cet écran donnera ensuite la commande pour vos propres résultats. `` |
| draft | `wizard.dashboard.apps.chatgpt` | `` ChatGPT's desktop app is connected by hand: the guide has the steps. `` | `` L'application de bureau ChatGPT se connecte à la main : le guide donne les étapes. `` |
| draft | `wizard.dashboard.apps.none` | `` There is no connection for {app} yet. `` | `` Il n'existe pas encore de connexion pour {app}. `` |
| draft | `wizard.dashboard.apps.all` | `` Rapid MMM connects to Claude Desktop, Claude Code, Cursor and Antigravity. ``<br>when no command is shown | `` Rapid MMM se connecte à Claude Desktop, Claude Code, Cursor et Antigravity. `` |
| draft | `wizard.dashboard.apps.how` | `` How to connect an app `` | `` Comment connecter une application (page en anglais) `` |
| draft | `wizard.dashboard.ask` | `` Ask a question `` | `` Poser une question `` |
| draft | `wizard.dashboard.releases` | `` See new releases `` | `` Voir les nouvelles versions `` |
| draft | `wizard.dashboard.linkedin` | `` Connect on LinkedIn `` | `` Me retrouver sur LinkedIn `` |
| draft | `wizard.dashboard.finish` | `` Finish `` | `` Terminer `` |
| draft | `wizard.dashboard.finish.what` | `` This stops the wizard. Your files stay in {folder}. `` | `` Cela arrête l'assistant de configuration. Vos fichiers restent dans {folder}. `` |
| draft | `wizard.ask.title` | `` Ask the community `` | `` Demander à la communauté `` |
| draft | `wizard.ask.public` | `` Anyone can read this post. Don't name a client or paste your data. `` | `` Tout le monde peut lire ce message. Ne nommez aucun client et ne collez pas vos données. `` |
| draft | `wizard.ask.question` | `` Your question, in one line `` | `` Votre question, en une ligne `` |
| draft | `wizard.ask.empty` | `` Write your question first. `` | `` Écrivez d'abord votre question. `` |
| draft | `wizard.ask.details` | `` Details `` | `` Détails `` |
| draft | `wizard.ask.details_help` | `` What you did, and what you expected. `` | `` Ce que vous avez fait, et ce que vous attendiez. `` |
| draft | `wizard.ask.added` | `` Added for you. Remove any line you don't want to share. ``<br>above the step, the versions and the system, which stay in English: the post is public | `` Ajouté pour vous. Supprimez les lignes que vous ne voulez pas partager. `` |
| draft | `wizard.ask.remove` | `` Remove `` | `` Supprimer `` |
| draft | `wizard.ask.note` | `` Nothing is public until you press GitHub's own button. You sign in there with your own account. `` | `` Rien n'est public tant que vous n'avez pas cliqué sur le bouton de GitHub. Vous vous y connectez avec votre propre compte. `` |
| draft | `wizard.ask.cancel` | `` Cancel `` | `` Annuler `` |
| draft | `wizard.ask.go` | `` Continue on GitHub `` | `` Continuer sur GitHub `` |
| draft | `wizard.ask.copied` | `` Your text is copied. Paste it into GitHub's form. ``<br>when the text is too long for a link | `` Votre texte est copié. Collez-le dans le formulaire de GitHub. `` |
| draft | `wizard.closed` | `` You can close this page ``<br>after Finish, a page of its own; the next two go under it | `` Vous pouvez fermer cette page `` |
| draft | `wizard.closed.stopped` | `` The wizard has stopped. `` | `` L'assistant de configuration est arrêté. `` |
| draft | `wizard.closed.again` | `` To open it again, run {command}. `` | `` Pour le rouvrir, exécutez {command}. `` |

## The tools' sentences, as the dashboard shows them

| | Key | English | Français |
|---|---|---|---|
| draft | `tool.rhat_ok` | `` Max R-hat is {value}{named, select, true { ({parameter})} other {}}, at most {ok}. `` | `` Le R-hat maximal est de {value}{named, select, true { ({parameter})} other {}}, au plus {ok}. `` |
| draft | `tool.rhat_review` | `` Max R-hat is {value}{named, select, true { ({parameter})} other {}}: above {ok}, so the chains aren't fully converged; run longer chains before trusting the intervals. `` | `` Le R-hat maximal est de {value}{named, select, true { ({parameter})} other {}} : au-dessus de {ok}, les chaînes n'ont donc pas entièrement convergé ; allongez-les avant de vous fier aux intervalles. `` |
| draft | `tool.rhat_fail` | `` Max R-hat is {value}{named, select, true { ({parameter})} other {}}: above {ok}, so the chains did not converge; the results are unreliable. `` | `` Le R-hat maximal est de {value}{named, select, true { ({parameter})} other {}} : au-dessus de {ok}, les chaînes n'ont donc pas convergé ; les résultats ne sont pas fiables. `` |
| draft | `tool.rhat_undefined` | `` R-hat is undefined for {n} varying parameter element(s) (e.g. {parameter}): one chain, or a chain that didn't move, can't be judged. `` | `` Le R-hat est indéfini pour {n} élément(s) de paramètres variables (par ex. {parameter}) : une chaîne unique, ou une chaîne qui n'a pas bougé, ne peut pas être évaluée. `` |
| draft | `tool.regions_wrong` | `` The model is missing a region that is in its data ({regions}). Before version 0.12.3, a region coded NA, N/A, null or None was read as a blank cell, so its rows were left out or replaced another region's. The totals and returns are wrong: refit the model with 0.12.3 or later. `` | `` Il manque au modèle une région présente dans ses données ({regions}). Avant la version 0.12.3, une région codée NA, N/A, null ou None était lue comme une cellule vide : ses lignes étaient omises ou remplaçaient celles d'une autre région. Les totaux et les rendements sont faux : réajustez le modèle avec la version 0.12.3 ou une version ultérieure. `` |
| draft | `tool.weeks_short` | `` {n, plural, one {# region-week} other {# region-weeks}} had no row in the data this model was fitted on ({regions}). Those weeks' sales and spend were left out or read as zero, so if the regions were trading, the totals and returns are wrong: add the rows and fit the model again. If a region opened partway through, leave it out or start the data at its first week, and fit the model again. `` | `` {n, plural, one {# semaine-région n'avait} other {# semaines-régions n'avaient}} aucune ligne dans les données sur lesquelles ce modèle a été ajusté ({regions}). Les ventes et les dépenses de ces semaines ont été omises ou lues comme nulles : si les régions étaient en activité, les totaux et les rendements sont faux ; ajoutez les lignes et réajustez le modèle. Si une région a ouvert en cours de période, retirez-la ou faites commencer les données à sa première semaine, puis réajustez le modèle. `` |
| draft | `tool.weeks_gap` | `` The data this model was fitted on had {n, plural, one {# week} other {# weeks}} missing from its period. Spend before a gap carried over into the week after it as if no time had passed, so the returns can be wrong: add the weeks and fit the model again. `` | `` Il manque {n, plural, one {# semaine} other {# semaines}} à la période couverte par les données sur lesquelles ce modèle a été ajusté. Les dépenses antérieures à une interruption ont été reportées sur la semaine suivante comme si aucun temps ne s'était écoulé : les rendements peuvent donc être faux ; ajoutez les semaines et réajustez le modèle. `` |
| draft | `tool.divergences_none` | `` No divergent transitions. `` | `` Aucune transition divergente. `` |
| draft | `tool.divergences_review` | `` {n} divergent transitions ({share} of draws): the sampler struggled in part of the posterior, so treat intervals with care. `` | `` {n} transitions divergentes ({share} des tirages) : l'échantillonneur a eu du mal dans une partie de la loi a posteriori ; lisez les intervalles avec prudence. `` |
| draft | `tool.divergences_fail` | `` {n} divergent transitions ({share} of draws): above {limit}, so the posterior is not reliably explored. `` | `` {n} transitions divergentes ({share} des tirages) : au-dessus de {limit}, la loi a posteriori n'est donc pas explorée de façon fiable. `` |
| draft | `tool.ess` | `` Minimum bulk ESS is {value}{named, select, true { ({parameter})} other {}}. ``<br>ESS: effective sample size | `` L'ESS bulk minimal est de {value}{named, select, true { ({parameter})} other {}}. `` |
| draft | `tool.ess_low` | `` Minimum bulk ESS is {value}{named, select, true { ({parameter})} other {}}; below {limit}, so draw more samples before trusting the intervals. ``<br>ESS: effective sample size | `` L'ESS bulk minimal est de {value}{named, select, true { ({parameter})} other {}} ; sous {limit}, faites plus de tirages avant de vous fier aux intervalles. `` |
| draft | `tool.not_assessed` | `` {check} not assessed: {why}. The status is held at REVIEW until it can be checked. `` | `` {check} : non évalué, car {why}. Le statut reste à revoir tant que ce contrôle n'est pas possible. `` |
| draft | `tool.no.rhat` | `` the export records no R-hat ``<br>a reason, after a colon | `` l'export ne contient pas de R-hat `` |
| draft | `tool.no.divergences` | `` the export records no divergence count ``<br>a reason, after a colon | `` l'export ne contient pas le nombre de divergences `` |
| draft | `tool.no.draws` | `` the export records divergences but not the number of draws ``<br>a reason, after a colon | `` l'export contient les divergences, mais pas le nombre de tirages `` |
| draft | `tool.no.ess` | `` the export records no bulk effective sample size ``<br>a reason, after a colon | `` l'export ne contient pas la taille effective d'échantillon (bulk) `` |
| draft | `tool.no.fit` | `` the export records no fit figures ``<br>a reason, after a colon | `` l'export ne contient aucune mesure d'ajustement `` |
| draft | `tool.no.holdout_figure` | `` the holdout has no {value} ``<br>a reason, after a colon | `` la période de test n'a pas de {value} `` |
| draft | `tool.no.holdout_both` | `` the holdout has no R² or MAPE ``<br>a reason, after a colon | `` la période de test n'a ni R² ni MAPE `` |
| draft | `tool.no.fit_figure` | `` the export records no {value} ``<br>a reason, after a colon | `` l'export ne contient pas de {value} `` |
| draft | `tool.no.robyn_message` | `` the export has no convergence message saying converged or NOT converged ``<br>a reason, after a colon | `` l'export n'a aucun message de convergence indiquant si le modèle a convergé ou non `` |
| draft | `tool.fit_holdout` | `` Holdout R² {r2}, MAPE {mape}. `` | `` Hors échantillon : R² {r2}, MAPE {mape}. `` |
| draft | `tool.fit_in_sample` | `` In-sample R² {r2}, MAPE {mape}. `` | `` Dans l'échantillon : R² {r2}, MAPE {mape}. `` |
| draft | `tool.fit_holdout_mape` | `` Holdout MAPE {mape}. `` | `` Hors échantillon : MAPE {mape}. `` |
| draft | `tool.fit_holdout_r2` | `` Holdout R² {r2}. `` | `` Hors échantillon : R² {r2}. `` |
| draft | `tool.fit_in_sample_mape` | `` In-sample MAPE {mape}. `` | `` Dans l'échantillon : MAPE {mape}. `` |
| draft | `tool.fit_in_sample_r2` | `` In-sample R² {r2}. `` | `` Dans l'échantillon : R² {r2}. `` |
| draft | `tool.fit_r2_held` | `` Holdout R² is {r2}: the model predicts held-out weeks worse than their average. `` | `` Le R² hors échantillon est de {r2} : le modèle prédit les semaines mises de côté moins bien que leur moyenne. `` |
| draft | `tool.fit_r2_fitted` | `` In-sample R² is {r2}: the model predicts the weeks it was fitted on worse than their average. `` | `` Le R² dans l'échantillon est de {r2} : le modèle prédit les semaines sur lesquelles il a été ajusté moins bien que leur moyenne. `` |
| draft | `tool.fit_mape_held` | `` Holdout error is high: MAPE {mape} on weeks the model didn't see (above {limit}). `` | `` L'erreur hors échantillon est élevée : MAPE de {mape} sur des semaines que le modèle n'a pas vues (au-dessus de {limit}). `` |
| draft | `tool.fit_mape_fitted` | `` In-sample error is high: MAPE {mape} on weeks the model was fitted on (above {limit}). `` | `` L'erreur dans l'échantillon est élevée : MAPE de {mape} sur des semaines sur lesquelles le modèle a été ajusté (au-dessus de {limit}). `` |
| draft | `tool.engine_review` | `` The engine's own review of the whole model says REVIEW. `` | `` L'examen de l'ensemble du modèle par le moteur lui-même indique : à revoir. `` |
| draft | `tool.engine_fail` | `` The engine's own review of the whole model says FAIL. `` | `` L'examen de l'ensemble du modèle par le moteur lui-même indique : échec. `` |
| draft | `tool.no.engine_status` | `` the export records no status of the engine's own ``<br>a reason, after a colon | `` l'export ne contient pas le statut donné par le moteur lui-même `` |
| draft | `tool.no.engine_checks` | `` the export lists no checks of the engine's own ``<br>a reason, after a colon | `` l'export ne liste aucun contrôle du moteur lui-même `` |
| draft | `tool.no.robyn_convergence` | `` the export doesn't say whether Robyn's search converged ``<br>a reason, after a colon | `` l'export ne dit pas si la recherche de Robyn a convergé `` |
| draft | `tool.standard` | `` R-hat <= {ok} pass, <= {review} review, above fail; divergences none pass, <= {share} of draws review, above fail; minimum bulk ESS >= {ess} pass, >= {low} review, below fail. `` | `` R-hat <= {ok} accepté, <= {review} à revoir, au-dessus échec ; aucune divergence accepté, <= {share} des tirages à revoir, au-dessus échec ; ESS bulk minimal >= {ess} accepté, >= {low} à revoir, en dessous échec. `` |
| draft | `tool.verdict.healthy` | `` The model passed all of its exported quality checks. `` | `` Le modèle a passé tous les contrôles de qualité exportés. `` |
| draft | `tool.verdict.caution` | `` The model passed the critical checks, but some results need a closer look before you act on them. `` | `` Le modèle a passé les contrôles critiques, mais certains résultats demandent un examen plus attentif avant d'agir. `` |
| draft | `tool.verdict.unreliable` | `` The model failed at least one critical check. Don't base budget decisions on it until the issues below are fixed. `` | `` Le modèle a échoué à au moins un contrôle critique. Ne fondez aucune décision budgétaire dessus tant que les points ci-dessous ne sont pas corrigés. `` |
| draft | `tool.leak.robyn` | `` Not a clean holdout: Robyn fits its Prophet trend, season and holiday terms, and sets its ridge penalty range, using the outcome of every week, held-out weeks included, so the held-out fit is somewhat optimistic. `` | `` Test non étanche : Robyn ajuste ses termes Prophet de tendance, de saison et de jours fériés, et fixe la plage de sa pénalité ridge, avec le résultat de toutes les semaines, y compris celles mises de côté ; l'ajustement hors échantillon est donc un peu optimiste. `` |
| draft | `tool.leak.meridian` | `` Not a clean holdout: Meridian's KPI scaling includes the held-out weeks (its holdout masks only the likelihood), so the held-out fit is somewhat optimistic. `` | `` Test non étanche : la mise à l'échelle du KPI par Meridian inclut les semaines mises de côté (seule la vraisemblance les masque) ; l'ajustement hors échantillon est donc un peu optimiste. `` |
| draft | `tool.leak.in_model` | `` Not a clean holdout: an in-model experiment's measured weeks overlap the holdout, so its readout (the outcome in held-out weeks) went into the fit (experiment_holdout_overlap). `` | `` Test non étanche : les semaines mesurées d'un test simulé dans le modèle recoupent la période de test ; son résultat (celui de semaines mises de côté) est donc entré dans l'ajustement (experiment_holdout_overlap). `` |
| draft | `tool.leak.not_clean` | `` Not a clean holdout. `` | `` Test non étanche. `` |
| draft | `tool.leak.train_only` | `` Train-only KPI scaling applied: no held-out revenue in the KPI scaling. Meridian's total-KPI prior inputs still use every week. `` | `` Mise à l'échelle du KPI sur les seules semaines d'apprentissage : aucun chiffre d'affaires mis de côté n'y entre. Les entrées des a priori de Meridian fondées sur le KPI total utilisent encore toutes les semaines. `` |
| draft | `tool.meridian.baseline` | `` The posterior probability that the baseline is negative is {value}. We recommend visually inspecting the baseline time series in the Model Fit charts to confirm this. ``<br>tool.meridian.*: the sentences of Meridian's own review, as it writes them | `` La probabilité a posteriori que le niveau de base soit négatif est de {value}. Nous recommandons d'examiner la série temporelle du niveau de base dans les graphiques d'ajustement du modèle pour le confirmer. `` |
| draft | `tool.meridian.predictive` | `` The Bayesian posterior predictive p-value is {value}. The observed total outcome is consistent with the model's posterior predictive distribution. `` | `` La valeur p prédictive a posteriori bayésienne est de {value}. Le résultat total observé est cohérent avec la loi prédictive a posteriori du modèle. `` |
| draft | `tool.meridian.fit` | `` R-squared = {value1} (All), {value2} (Train), {value3} (Test); MAPE = {value4} (All), {value5} (Train), {value6} (Test); wMAPE = {value7} (All), {value8} (Train), {value9} (Test). These goodness-of-fit metrics are intended for guidance and relative comparison. `` | `` R² = {value1} (total), {value2} (apprentissage), {value3} (test) ; MAPE = {value4} (total), {value5} (apprentissage), {value6} (test) ; wMAPE = {value7} (total), {value8} (apprentissage), {value9} (test). Ces mesures d'ajustement servent de repère et de comparaison relative. `` |
| draft | `tool.meridian.learned` | `` The model has successfully learned from the data. This is a positive sign that your data was informative. `` | `` Le modèle a bien appris des données. C'est un signe positif : vos données étaient informatives. `` |
| draft | `tool.meridian.plausible` | `` All channels have plausible ROI estimates. `` | `` Tous les canaux ont des estimations de ROI plausibles. `` |
| draft | `tool.meridian.variance` | `` All channels have acceptable ROI variance. `` | `` Tous les canaux ont une variance de ROI acceptable. `` |
| draft | `tool.meridian.controls` | `` All channels have sufficient correlation with control variables. `` | `` Tous les canaux ont une corrélation suffisante avec les variables de contrôle. `` |
| draft | `tool.robyn.range` | `` {n} Pareto-optimal models in the selected cluster give the range (model-selection spread, not a posterior). `` | `` {n} modèles Pareto-optimaux du groupe retenu donnent l'intervalle (écart de sélection de modèles, et non une loi a posteriori). `` |
| draft | `tool.robyn.few` | `` Only {n} Pareto-optimal model(s) in the selected cluster, so the range across them understates uncertainty. `` | `` Seulement {n} modèle(s) Pareto-optimal(aux) dans le groupe retenu : l'étendue entre eux sous-estime l'incertitude. `` |
| draft | `tool.robyn.converged` | `` Robyn's Nevergrad search converged on every objective. `` | `` La recherche Nevergrad de Robyn a convergé sur tous les objectifs. `` |
| draft | `tool.robyn.not_settled` | `` Robyn's Nevergrad search did not settle: {detail}. Run more iterations. `` | `` La recherche Nevergrad de Robyn ne s'est pas stabilisée : {detail}. Lancez plus d'itérations. `` |
| draft | `tool.robyn.holdout` | `` Holdout R² {r2}, MAPE {mape} on the {n} test weeks ({start} to {end}); NRMSE train {nrmse}. Robyn chose models on the first half of the configured holdout (validation), so only the second half is reported. `` | `` Hors échantillon : R² {r2}, MAPE {mape} sur les {n} semaines de test ({start} à {end}) ; NRMSE d'ajustement {nrmse}. Robyn a choisi ses modèles sur la première moitié de la période mise de côté (validation) : seule la seconde moitié est donc présentée. `` |
| draft | `tool.robyn.holdout_search` | `` Holdout R² {r2}, MAPE {mape} on the {n} test weeks ({start} to {end}); NRMSE train {nrmse}. Robyn's search used the first {n2} held-out weeks (validation), so only the last {n3} are reported. `` | `` Hors échantillon : R² {r2}, MAPE {mape} sur les {n} semaines de test ({start} à {end}) ; NRMSE d'ajustement {nrmse}. La recherche de Robyn a utilisé les {n2} premières semaines mises de côté (validation) : seules les {n3} dernières sont donc présentées. `` |
| draft | `tool.robyn.picked_on_test` | `` The final model was also picked by Robyn's error_score, which in Robyn 3.12.1 uses the error on the weeks reported as the test, so none of the held-out weeks is unseen. `` | `` Le modèle final a aussi été choisi selon le score error_score de Robyn qui, dans Robyn 3.12.1, utilise l'erreur sur les semaines présentées comme test : aucune des semaines mises de côté n'est donc vraiment non vue. `` |
| draft | `tool.robyn.at_limit` | `` {name}: {param} {value} is at or near {limit}, an end of its search range ({lo} to {hi}), so the range may be setting it, not the data. `` | `` {name} : {param} {value} est à {limit} ou proche de {limit}, une extrémité de sa plage de recherche ({lo} à {hi}) ; c'est donc peut-être la plage qui fixe cette valeur, et non les données. `` |
| draft | `tool.robyn.in_sample` | `` In-sample R² {r2}; no holdout window, so fit on unseen weeks isn't checked. `` | `` Dans l'échantillon : R² {r2} ; aucune période de test, l'ajustement sur des semaines non vues n'est donc pas vérifié. `` |
| draft | `tool.robyn.rssd_ok` | `` DECOMP.RSSD {value}: effect shares stay close to spend shares. `` | `` DECOMP.RSSD {value} : les parts d'effet restent proches des parts de dépenses. `` |
| draft | `tool.robyn.rssd_far` | `` DECOMP.RSSD {value}: the model's effect shares are far from the spend shares (above {limit}, a rule of thumb). That can be right, but check it against experiments. `` | `` DECOMP.RSSD {value} : les parts d'effet du modèle sont loin des parts de dépenses (au-dessus de {limit}, une règle empirique). Cela peut être juste, mais vérifiez-le avec des tests. `` |
| draft | `tool.robyn.lift_ok` | `` The selected model matches the lift tests within {share}. `` | `` Le modèle retenu concorde avec les tests à {share} près. `` |
| draft | `tool.robyn.lift_miss` | `` The selected model misses a lift test by {share} (MAPE.LIFT; above {limit} needs a look). `` | `` Le modèle retenu s'écarte d'un test de {share} (MAPE.LIFT ; au-dessus de {limit}, à examiner). `` |
| draft | `tool.masked` | `` {n} region-weeks are masked out of the likelihood (exclude_geo_weeks, through Meridian's holdout); the fit metrics' Test split is those weeks, not a validation holdout. Meridian's KPI scaling still includes them, which is negligible for a few region-weeks. `` | `` {n} semaines-régions sont masquées de la vraisemblance (exclude_geo_weeks, par la période de test de Meridian) ; la partie Test des mesures d'ajustement correspond à ces semaines, et non à une validation. La mise à l'échelle du KPI par Meridian les inclut encore, ce qui est négligeable pour quelques semaines-régions. `` |
| draft | `tool.masked_fit` | `` Fit metrics cover the fitted region-weeks only (Meridian's Train split): the masked weeks (exclude_geo_weeks) went through Meridian's holdout but are anomalies, not a test set, so they are scored nowhere. `` | `` Les mesures d'ajustement ne couvrent que les semaines-régions ajustées (partie Train de Meridian) : les semaines masquées (exclude_geo_weeks) sont passées par la période de test de Meridian, mais ce sont des anomalies et non un jeu de test ; elles ne sont donc évaluées nulle part. `` |
| draft | `tool.shape.none` | `` Curve shape not identifiable from this data for {names} (too few spend levels): don't trust predictions at other spend levels; a scale-up test would help `` | `` Forme de la courbe impossible à identifier avec ces données pour {names} (trop peu de niveaux de dépenses) : ne vous fiez pas aux prédictions à d'autres niveaux de dépenses ; un test de hausse aiderait `` |
| draft | `tool.shape.weak` | `` Curve shape weakly identified for {names}: returns near current spend are reliable, large moves rely partly on assumptions `` | `` Forme de la courbe faiblement identifiée pour {names} : les rendements proches des dépenses actuelles sont fiables, les grands mouvements reposent en partie sur des hypothèses `` |
| draft | `tool.shape.weak_too` | `` weakly identified for {names}: returns near current spend are reliable, large moves rely partly on assumptions ``<br>follows tool.shape.none: the curve's shape is weakly identified | `` faiblement identifiée pour {names} : les rendements proches des dépenses actuelles sont fiables, les grands mouvements reposent en partie sur des hypothèses `` |
| draft | `tool.shape.concave_but` | `` {name}'s estimated curve is concave, but {n} of {of} {kind, select, models {models} other {posterior draws}} give a curve that is not concave. `` | `` La courbe estimée de {name} est concave, mais {n} {kind, select, models {modèles} other {tirages a posteriori}} sur {of} donnent une courbe qui ne l'est pas. `` |
| draft | `tool.shape.not_concave` | `` {name}'s curve is not concave: the return on extra spend rises between {lo} and {hi} (an S-shaped curve), so marginal ROI does not fall steadily with spend there. `` | `` La courbe de {name} n'est pas concave : le rendement des dépenses supplémentaires monte entre {lo} et {hi} (courbe en S) ; le ROI marginal n'y baisse donc pas régulièrement avec les dépenses. `` |
| draft | `tool.shape.draws` | `` {n} of {of} {kind, select, models {models} other {posterior draws}} give a curve that is not concave. `` | `` {n} {kind, select, models {modèles} other {tirages a posteriori}} sur {of} donnent une courbe qui n'est pas concave. `` |
| draft | `tool.cal.none` | `` Not calibrated: this channel's ROI comes from the model alone. `` | `` Non calibré : le ROI de ce canal vient du modèle seul. `` |
| draft | `tool.cal.lift` | `` Calibrated with experiment: lift test ROI {roi}{given, select, true { (SE {se})} other {}}{dated, select, true {, {start} to {end}} other {}}. ``<br>SE: standard error | `` Calibré avec un test : ROI du test {roi}{given, select, true { (erreur type {se})} other {}}{dated, select, true {, {start} à {end}} other {}}. `` |
| draft | `tool.cal.in_model` | `` Calibrated with experiment: experiment {id}, simulated inside the model over its {n} measured weeks: measured lift {value}, the fit predicts {median} (90% {lo} to {hi}). `` | `` Calibré avec un test : test {id}, simulé dans le modèle sur ses {n} semaines mesurées ; effet mesuré {value}, l'ajustement prédit {median} (90 % : {lo} à {hi}). `` |
| draft | `tool.cal.converted` | `` Calibrated with experiment: experiment {id}, converted into an ROI prior with median {median} (90% {lo} to {hi}). `` | `` Calibré avec un test : test {id}, converti en a priori de ROI de médiane {median} (90 % : {lo} à {hi}). `` |
| draft | `tool.cal.how_prior` | `` The model's ROI prior for this channel was built from {one, select, true {this test} other {these tests}}. `` | `` L'a priori de ROI du modèle pour ce canal a été construit à partir de {one, select, true {ce test} other {ces tests}}. `` |
| draft | `tool.cal.how_in_model` | `` The model was fitted with {one, select, true {this test} other {these tests}} simulated inside it (the regions, weeks and spend change, through its carryover and curve), as an extra observation of the measured lift. `` | `` Le modèle a été ajusté avec {one, select, true {ce test simulé} other {ces tests simulés}} à l'intérieur (régions, semaines et variation des dépenses, à travers sa rémanence et sa courbe), comme observation supplémentaire de l'effet mesuré. `` |
| draft | `tool.cal.how_likelihood` | `` The model was fitted with {one, select, true {this test} other {these tests}} as extra observations, which pull its response curve toward {whose, select, one {the test's} other {the tests'}} result. `` | `` Le modèle a été ajusté avec {one, select, true {ce test} other {ces tests}} comme observations supplémentaires, qui tirent sa courbe de réponse vers {whose, select, one {le résultat du test} other {les résultats des tests}}. `` |
| draft | `tool.cal.how_objective` | `` Robyn used {one, select, true {this test} other {these tests}} as a third objective when choosing among its models: models whose effect in the test window is far from the measured lift ranked lower. It doesn't constrain the curve directly. `` | `` Robyn a utilisé {one, select, true {ce test} other {ces tests}} comme troisième objectif pour choisir parmi ses modèles : ceux dont l'effet pendant le test est loin de l'effet mesuré ont été moins bien classés. Cela ne contraint pas directement la courbe. `` |
| draft | `tool.cal.how_objective_lift` | `` The selected model's effect in the test window: {value} vs measured {median}. `` | `` Effet du modèle retenu pendant le test : {value} vs {median} mesuré. `` |
| draft | `tool.limit.none` | `` No limit on how far a channel moves from today's spend (max_change_pct to set one). `` | `` Aucune limite à l'écart entre un canal et ses dépenses actuelles (max_change_pct pour en fixer une). `` |
| draft | `tool.limit.share` | `` Each channel's spend stays within {pct} of its current share of the budget (max_change_pct to change it). `` | `` Les dépenses de chaque canal restent à {pct} près de sa part actuelle du budget (max_change_pct pour modifier). `` |
| draft | `tool.limit.grade` | `` Each channel's spend stays within its grade's limit of its current share of the budget ({limits}; max_change_pct to change it). `` | `` Les dépenses de chaque canal restent dans la limite de son niveau, autour de sa part actuelle du budget ({limits} ; max_change_pct pour modifier). `` |
| draft | `tool.limit.no_file` | `` No grades file was found, so each channel's spend stays within {pct} of its current share of the budget (max_change_pct to change it). `` | `` Aucun fichier de niveaux n'a été trouvé : les dépenses de chaque canal restent donc à {pct} près de sa part actuelle du budget (max_change_pct pour modifier). `` |
| draft | `tool.limit.no_grade` | `` {names} {names_n, plural, one {has} other {have}} no grade, so {names_n, plural, one {it stays} other {they stay}} within {pct}. `` | `` Sans niveau : {names}, {names_n, plural, one {maintenu} other {maintenus}} donc à {pct} près. `` |
| draft | `tool.limit.unchecked_channel` | `` {name}: agreement not checked ``<br>grade.unchecked_channel, as a sentence in the optimiser's note | `` {name} : accord non vérifié `` |
| draft | `tool.limit.unchecked_channels` | `` {n} channels: agreement not checked ``<br>grade.unchecked_channels, as a sentence in the optimiser's note | `` {n} canaux : accord non vérifié `` |
| draft | `tool.limit.at` | `` Held at the limit, where the model would go further: {items}. `` | `` Retenus à la limite, là où le modèle irait plus loin : {items}. `` |
| draft | `tool.limit.moved` | `` {name} ({way, select, cut {cut} other {raised}} {pct}{graded, select, true {, grade {grade}} other {}}) ``<br>one item of tool.limit.at | `` {name} ({way, select, cut {baisse} other {hausse}} de {pct}{graded, select, true {, niveau {grade}} other {}}) `` |
| draft | `tool.limit.held` | `` {name} (held at {where, select, share {today's share} spend {today's spend} other {its share of the budget}}{graded, select, true {, grade {grade}} other {}}) ``<br>one item of tool.limit.at | `` {name} (maintenu à {where, select, share {sa part actuelle} spend {ses dépenses actuelles} other {sa part du budget}}{graded, select, true {, niveau {grade}} other {}}) `` |
| draft | `tool.basis` | `` Switch-off ROI for every model: the outcome lost if the channel were off for the whole period, per unit of its spend, including any synergy the channel is part of. `` | `` ROI d'arrêt pour tous les modèles : le résultat perdu si le canal était coupé pendant toute la période, par unité dépensée, y compris les synergies auxquelles il participe. `` |
| draft | `tool.basis.direct` | `` {models} {models_n, plural, one {reports} other {report}} this directly `` | `` {models} le {models_n, plural, one {donne} other {donnent}} directement `` |
| draft | `tool.basis.synergy` | `` {models} {models_n, plural, one {adds its} other {add their}} synergy to the channel's own effect `` | `` {models} {models_n, plural, one {ajoute sa} other {ajoutent leur}} synergie à l'effet propre du canal `` |
| draft | `tool.basis.own_one` | `` {model}'s own-effect ROI is not compared. `` | `` Le ROI d'effet propre de {model} n'est pas comparé. `` |
| draft | `tool.basis.own` | `` Their own-effect ROIs are not compared. `` | `` Leurs ROI d'effet propre ne sont pas comparés. `` |
| draft | `tool.basis.optimiser` | `` The optimiser runs on each model as loaded, synergy included. `` | `` L'optimiseur utilise chaque modèle tel que chargé, synergie comprise. `` |
| draft | `tool.wide` | `` ROI is too uncertain in {models} to compare: {models_n, plural, one {its interval is} other {its intervals are}} wider than the ROI itself `` | `` ROI trop incertain dans {models} pour comparer : {models_n, plural, one {son intervalle est plus large} other {leurs intervalles sont plus larges}} que le ROI lui-même `` |
| draft | `tool.overlap` | `` ROI intervals overlap by {laps} of the narrower one ({enough, select, yes {at least} other {less than}} {need}) `` | `` Les intervalles de ROI se recoupent sur {laps} du plus étroit ({enough, select, yes {au moins} other {moins de}} {need}) `` |
| draft | `tool.overlap_just` | `` just under {share} `` | `` juste sous {share} `` |
| draft | `tool.points` | `` No posterior draws, so point ROIs are compared: they differ by {share} ({enough, select, yes {within} other {more than}} {need}) `` | `` Pas de tirages a posteriori : ce sont donc les ROI ponctuels qui sont comparés ; ils diffèrent de {share} ({enough, select, yes {au plus} other {plus de}} {need}) `` |
| draft | `tool.apart` | `` Two models' ROI intervals don't overlap `` | `` Les intervalles de ROI de deux modèles ne se recoupent pas `` |
| draft | `tool.signs` | `` Two models' ROI medians have opposite signs ({lo} and {hi}) `` | `` Les médianes de ROI de deux modèles sont de signes opposés ({lo} et {hi}) `` |
| draft | `tool.too_wide_for_b` | `` An interval wider than its estimate (relative width above 1) can't support B, so the agreement doesn't support the estimate (round 2, R2) ``<br>B is a grade | `` Un intervalle plus large que son estimation (largeur relative supérieure à 1) ne permet pas le niveau B : l'accord n'appuie donc pas l'estimation (round 2, R2) `` |
| draft | `tool.way.both_increase` | `` both increase ``<br>tool.way.*: what the models would do with a channel's budget | `` les deux augmentent `` |
| draft | `tool.way.both_decrease` | `` both decrease `` | `` les deux réduisent `` |
| draft | `tool.way.both_hold` | `` both hold `` | `` les deux maintiennent `` |
| draft | `tool.way.all_increase` | `` all increase `` | `` tous augmentent `` |
| draft | `tool.way.all_decrease` | `` all decrease `` | `` tous réduisent `` |
| draft | `tool.way.all_hold` | `` all hold `` | `` tous maintiennent `` |
| draft | `tool.optimiser` | `` Each model's optimize_budget (objective {id}) at its own current total spend, on channel curves only. `` | `` optimize_budget de chaque modèle (objectif {id}), à ses propres dépenses totales actuelles, sur les courbes par canal uniquement. `` |
| draft | `tool.hold_band` | `` A change within ±{pct} counts as hold. `` | `` Une variation de ±{pct} au plus compte comme un maintien. `` |
| draft | `tool.not_compared` | `` {names} {names_n, plural, one {isn't} other {aren't}} compared: {models} {models_n, plural, one {doesn't} other {don't}} include {names_n, plural, one {it} other {them}}. ``<br>names: channels | `` {names, cap} {names_n, plural, one {n'entre} other {n'entrent}} pas dans la comparaison : {models} ne {names_n, plural, one {l'} other {les }}{models_n, plural, one {inclut} other {incluent}} pas. `` |
| draft | `tool.advice_not_compared` | `` {model}'s budget advice isn't compared: it doesn't include {names}. ``<br>names: channels | `` Les conseils budgétaires de {model} ne sont pas comparés : il n'inclut pas {names}. `` |
| draft | `tool.no_advice` | `` Fewer than two models include every channel, so there is no budget advice to compare. `` | `` Moins de deux modèles incluent tous les canaux : il n'y a donc pas de conseils budgétaires à comparer. `` |
| draft | `tool.no_window` | `` No holdout window recorded for {models}, so holdout fit can't be compared. `` | `` Aucune période de test enregistrée pour {models} : l'ajustement hors échantillon ne peut donc pas être comparé. `` |
| draft | `tool.holdout_only` | `` Its holdout figures cover only {start} to {end}. `` | `` Ses chiffres hors échantillon ne couvrent que {start} à {end}. `` |
| draft | `tool.holdout_not_clean` | `` The holdout fit of {models} is not clean (see the fit caveats), so it looks slightly better against {models2} than it is. `` | `` L'ajustement hors échantillon de {models} n'est pas étanche (voir les réserves) : il paraît donc un peu meilleur face à {models2} qu'il ne l'est. `` |
| draft | `tool.same_data` | `` {model} was fitted on {file} ({hash}), which is {source} ({hash2}) plus a constant {column} column (= {value}): rebuilt from {source2} and checked, so it counts as the same data. `` | `` {model} a été ajusté sur {file} ({hash}), qui est {source} ({hash2}) plus une colonne {column} constante (= {value}) : reconstruit à partir de {source2} et vérifié, il compte donc comme les mêmes données. `` |
| draft | `tool.no_print_some` | `` {models} recorded no data fingerprint, so it can't be confirmed they were fitted on the same data as {models2}. `` | `` Aucune empreinte des données enregistrée pour {models} : on ne peut donc pas confirmer un ajustement sur les mêmes données que {models2}. `` |
| draft | `tool.no_print` | `` None of these models recorded a data fingerprint, so it can't be confirmed they were fitted on the same data `` | `` Aucun de ces modèles n'a enregistré d'empreinte des données : on ne peut donc pas confirmer qu'ils ont été ajustés sur les mêmes données `` |
| draft | `tool.generated` | `` {models} are generated sample models, made to illustrate one story, not fitted on data `` | `` {models} sont des modèles d'exemple générés, faits pour illustrer une histoire, et non ajustés sur des données `` |
| draft | `tool.health_care` | `` Model {model}'s health is {why}; treat its side of the comparison with care (see get_model_health). `` | `` Fiabilité du modèle {model} : {why} ; lisez son côté de la comparaison avec prudence (voir get_model_health). `` |
| draft | `tool.spread` | `` {models}'s {models_n, plural, one {interval is} other {intervals are}} the range across the Pareto-optimal models Robyn kept (model-selection spread, not a posterior), so overlap with a posterior interval compares different kinds of uncertainty. Read it as a rough guide. `` | `` Pour {models}, {models_n, plural, one {l'intervalle est l'étendue} other {les intervalles sont l'étendue}} sur les modèles Pareto-optimaux retenus par Robyn (écart de sélection de modèles, et non une loi a posteriori) : un recoupement avec un intervalle a posteriori compare donc deux types d'incertitude. À lire comme un repère approximatif. `` |
| draft | `tool.supplied` | `` {model}'s switch-off ROI for the channels in {items} includes a synergy supplied with the model (from an experiment or another model), not one it estimated. `` | `` Le ROI d'arrêt de {model} pour les canaux de {items} inclut une synergie fournie avec le modèle (issue d'un test ou d'un autre modèle), et non estimée par lui. `` |
| draft | `tool.pair` | `` {name} x {name2} ``<br>two channels whose effects add to each other | `` {name} x {name2} `` |
| draft | `tool.agree` | `` The models agree on {names}. `` | `` Les modèles s'accordent sur {names}. `` |
| draft | `tool.outlier` | `` {models} agree on {name}; {model} is the outlier ({why}). `` | `` {models} s'accordent sur {name} ; {model} s'écarte des autres ({why}). `` |
| draft | `tool.disagree` | `` They disagree on {name}'s ROI ({why}). `` | `` Ils divergent sur le ROI de {name} ({why}). `` |
| draft | `tool.roi` | `` {model} {roi} ({lo} to {hi}) `` | `` {model} {roi} ({lo} à {hi}) `` |
| draft | `tool.roi_range` | `` {model} {roi}, range {lo}–{hi} across {n} models `` | `` {model} {roi}, de {lo} à {hi} sur {n} modèles `` |
| draft | `tool.span` | `` {model} {lo}–{hi} `` | `` {model} {lo}–{hi} `` |
| draft | `tool.against` | `` {first} against {then} `` | `` {first} contre {then} `` |
| draft | `tool.lap` | `` {name} {share} ``<br>a channel and how far its ranges overlap | `` {name} {share} `` |
| draft | `tool.unclear_overlap` | `` {names} {names_n, plural, one {is} other {are}} inconclusive: {who, select, two {two of the models'} other {the models'}} ROI ranges overlap by {laps} of the narrower one, less than {need}. `` | `` Non concluant pour {names} : les intervalles de ROI {who, select, two {de deux des modèles} other {des modèles}} se recoupent sur {laps} du plus étroit, moins que {need}. `` |
| draft | `tool.unclear_one` | `` {name} is inconclusive: its ROI range in {model} is wider than the ROI itself. `` | `` Non concluant pour {name} : son intervalle de ROI dans {model} est plus large que le ROI lui-même. `` |
| draft | `tool.unclear_each` | `` {name} is inconclusive: its ROI ranges in {models} are each wider than the ROI itself. `` | `` Non concluant pour {name} : ses intervalles de ROI dans {models} sont chacun plus larges que le ROI lui-même. `` |
| draft | `tool.unclear_wide` | `` {names} are inconclusive: an ROI range is wider than the ROI itself ({why}). `` | `` Non concluant pour {names} : un intervalle de ROI est plus large que le ROI lui-même ({why}). `` |
| draft | `tool.in` | `` {name} in {models} ``<br>a channel, in the models named | `` {name} dans {models} `` |
| draft | `tool.advice` | `` Their budget advice conflicts on {name}: {items}. `` | `` Leurs conseils budgétaires s'opposent sur {name} : {items}. `` |
| draft | `tool.would` | `` {model} would {way, select, increase {increase} decrease {decrease} other {hold}} {it, select, one {it} other {them}} ``<br>it or them: the budget of the channels named before | `` {model} {way, select, increase {{it, select, one {l'augmenterait} other {les augmenterait}}} decrease {{it, select, one {le réduirait} other {les réduirait}}} other {{it, select, one {le maintiendrait} other {les maintiendrait}}}} `` |
| draft | `tool.advice_follows` | `` {names} {names_n, plural, one {conflict follows} other {conflicts follow}} from {names2} ({items}): the models rate {names_n, plural, one {it} other {them}} alike, but with the same total budget, moving money into or out of {names3} means taking it from or giving it to the other channels. `` | `` L'opposition sur {names} découle de celle sur {names2} ({items}) : les modèles {names_n, plural, one {l'évaluent} other {les évaluent}} de façon similaire, mais à budget total égal, déplacer de l'argent vers ou depuis {names3} revient à le prendre ou à le donner aux autres canaux. `` |
| draft | `tool.order_both` | `` Both rank channels by ROI in the same order. `` | `` Les deux classent les canaux par ROI dans le même ordre. `` |
| draft | `tool.order_same` | `` They rank channels by ROI in the same order. `` | `` Ils classent les canaux par ROI dans le même ordre. `` |
| draft | `tool.order_other` | `` They rank channels differently ({why}). `` | `` Ils classent les canaux différemment ({why}). `` |
| draft | `tool.next` | `` Before moving budget on {names}, run a lift test there (for example a geo holdout) and add the result to {who, select, both {both models'} other {every model's}} calibration, then compare again. `` | `` Avant de déplacer du budget sur {names}, lancez-y un test (par exemple un test géographique), ajoutez le résultat à la calibration {who, select, both {des deux modèles} other {de tous les modèles}}, puis comparez de nouveau. `` |
| draft | `tool.no_hinge` | `` Where they agree, the answer doesn't hinge on the choice of model. `` | `` Là où ils s'accordent, la réponse ne dépend pas du choix du modèle. `` |
| draft | `tool.q.model` | `` Did the model pass its checks? `` | `` Le modèle a-t-il passé ses contrôles ? `` |
| draft | `tool.found.settled` | `` the sampler settled `` | `` l'échantillonneur s'est stabilisé `` |
| draft | `tool.found.review` | `` the sampler needs review `` | `` l'échantillonneur est à revoir `` |
| draft | `tool.found.split` | `` the chains split (a stuck chain or competing modes) `` | `` les chaînes se séparent (une chaîne bloquée ou des modes concurrents) `` |
| draft | `tool.found.region_missing` | `` the model is missing a region that is in its data `` | `` il manque au modèle une région présente dans ses données `` |
| draft | `tool.found.failed` | `` the sampler failed `` | `` l'échantillonneur a échoué `` |
| draft | `tool.found.rarely` | `` on air in under 10% of weeks `` | `` diffusion dans moins de 10 % des semaines `` |
| draft | `tool.found.moves_with` | `` its spend moves with {names} `` | `` ses dépenses évoluent avec {names} `` |
| draft | `tool.found.not_measured` | `` its spend variation couldn't be measured `` | `` la variation de ses dépenses n'a pas pu être mesurée `` |
| draft | `tool.found.barely_week` | `` its spend barely varies from week to week while on air `` | `` ses dépenses varient à peine d'une semaine de diffusion à l'autre `` |
| draft | `tool.found.barely` | `` its spend barely varies within regions `` | `` ses dépenses varient à peine au sein des régions `` |
| draft | `tool.found.varies` | `` its spend varies enough to measure `` | `` ses dépenses varient assez pour être mesurées `` |
| draft | `tool.found.narrow_unchecked` | `` how far the data narrowed the starting range wasn't checked `` | `` nous n'avons pas vérifié à quel point les données ont resserré l'intervalle de départ `` |
| draft | `tool.found.narrowed_only` | `` the data narrowed the starting range by only {share} `` | `` les données n'ont resserré l'intervalle de départ que de {share} `` |
| draft | `tool.found.not_narrowed` | `` the data didn't narrow the starting range `` | `` les données n'ont pas resserré l'intervalle de départ `` |
| draft | `tool.found.agree` | `` the models' ranges agree `` | `` les intervalles des modèles concordent `` |
| draft | `tool.found.wide` | `` a model's range is wider than its estimate `` | `` l'intervalle d'un modèle est plus large que son estimation `` |
| draft | `tool.found.overlap` | `` ranges overlap {share} `` | `` les intervalles se recoupent sur {share} `` |
| draft | `tool.found.partly` | `` the ranges overlap only partly `` | `` les intervalles ne se recoupent qu'en partie `` |
| draft | `tool.found.outlier` | `` one model is the outlier ({model}) `` | `` un modèle s'écarte des autres ({model}) `` |
| draft | `tool.found.disagree` | `` the models disagree `` | `` les modèles sont en désaccord `` |
| draft | `tool.found.test_agrees` | `` a validated test agrees with the model `` | `` un test validé concorde avec le modèle `` |
| draft | `tool.found.test_not_free` | `` it was calibrated on that test, so the match isn't independent `` | `` il a été calibré sur ce test : la concordance n'est donc pas indépendante `` |
| draft | `tool.found.flagged` | `` a flagged readout agrees with the model `` | `` un résultat de test signalé concorde avec le modèle `` |
| draft | `tool.found.imprecise` | `` a test too imprecise to confirm the model `` | `` un test trop imprécis pour confirmer le modèle `` |
| draft | `tool.found.no_direction` | `` the model predicts no clear effect for this test `` | `` le modèle ne prévoit aucun effet net pour ce test `` |
| draft | `tool.found.still_no_direction` | `` calibrated on this test, the model still predicts no clear effect for it `` | `` calibré sur ce test, le modèle ne prévoit toujours aucun effet net pour ce test `` |
| draft | `tool.found.refused_no_direction` | `` calibration couldn't use this test, and the model predicts no clear effect for it `` | `` la calibration n'a pas pu utiliser ce test, et le modèle ne prévoit aucun effet net pour ce test `` |
| draft | `tool.found.contradicts` | `` a validated test contradicts the model `` | `` un test validé contredit le modèle `` |
| draft | `tool.found.cant_count` | `` a test that can't count: {why} `` | `` un test qui ne peut pas compter : {why} `` |
| draft | `tool.found.planned` | `` a test is planned, with no result yet `` | `` un test est prévu, sans résultat pour l'instant `` |
| draft | `tool.found.nothing` | `` nothing found against it `` | `` rien ne s'y oppose `` |
| draft | `tool.found.no_test` | `` no test on record `` | `` aucun test enregistré `` |
| draft | `tool.found.same_engine` | `` every model compared is the same engine `` | `` tous les modèles comparés viennent du même moteur `` |
| draft | `tool.found.one_healthy` | `` one healthy engine `` | `` un seul moteur fiable `` |
| draft | `tool.found.fits_of_one` | `` the healthy models are fits of one engine `` | `` les modèles fiables viennent tous d'un seul moteur `` |
| draft | `tool.found.one_model` | `` only one model compared `` | `` un seul modèle comparé `` |
| draft | `tool.found.not_compared_failed` | `` not compared: the model failed its health checks `` | `` non comparé : le modèle n'a pas passé ses contrôles de fiabilité `` |
| draft | `tool.found.not_compared_unknown` | `` not compared: the model's health is unknown `` | `` non comparé : la fiabilité du modèle est inconnue `` |
| draft | `tool.found.cant_compare` | `` the models can't be compared: {why} `` | `` les modèles ne peuvent pas être comparés : {why} `` |
| draft | `tool.found.no_sampler` | `` no sampler checks: {why} `` | `` aucun contrôle de l'échantillonneur : {why} `` |
| draft | `tool.found.holdout_failed` | `` the holdout check failed `` | `` le contrôle hors échantillon a échoué `` |
| draft | `tool.found.no_holdout` | `` the holdout check wasn't run: {why} `` | `` le contrôle hors échantillon n'a pas été effectué : {why} `` |
| draft | `tool.found.moved_no_channel` | `` the uncalibrated fit doesn't include this channel, so whether the test moved the estimate wasn't checked `` | `` l'ajustement non calibré n'inclut pas ce canal : nous n'avons donc pas vérifié si le test a déplacé l'estimation `` |
| draft | `tool.found.moved_unchecked` | `` whether the test moved the estimate wasn't checked `` | `` nous n'avons pas vérifié si le test a déplacé l'estimation `` |
| draft | `tool.found.no_posterior` | `` Robyn has no posterior `` | `` Robyn n'a pas de loi a posteriori `` |
| draft | `tool.found.model_failed` | `` the model failed its health checks `` | `` le modèle n'a pas passé ses contrôles de fiabilité `` |
| draft | `tool.found.model_unknown` | `` the model's health is unknown `` | `` la fiabilité du modèle est inconnue `` |
| draft | `tool.found.left_out` | `` an engine was left out, so the grade stays at most B `` | `` un moteur a été exclu : le niveau ne dépasse donc pas B `` |
| draft | `tool.found.blind_spot` | `` every model leans on the same assumption here (a shared blind spot) `` | `` tous les modèles reposent ici sur la même hypothèse (un angle mort commun) `` |
| draft | `tool.found.not_used` | `` test {id} wasn't used to adjust the models `` | `` le test {id} n'a pas servi à ajuster les modèles `` |
| draft | `tool.found.zero` | `` its result's 90% range includes zero `` | `` l'intervalle à 90 % de son résultat contient zéro `` |
| draft | `tool.kb.level` | `` high R-hat on the baseline: the national level and the regions trade a constant ``<br>tool.kb.*: known problems, each in a few words | `` R-hat élevé sur le niveau de base : le niveau national et les régions s'échangent une constante `` |
| draft | `tool.kb.speeds` | `` engines' baselines move at different speeds `` | `` les niveaux de base des moteurs évoluent à des vitesses différentes `` |
| draft | `tool.kb.carryover` | `` a benchmark carryover prior that is wrong for the brand pins the posterior at its edge `` | `` un a priori de rémanence standard, inadapté à la marque, bloque l'estimation à sa limite `` |
| draft | `tool.kb.target` | `` calibrating against switch-off ROI with a go-dark test `` | `` calibration du ROI d'arrêt avec un test d'arrêt `` |
| draft | `tool.kb.brand` | `` channels bought together trade a slow brand effect between chains `` | `` des canaux achetés ensemble s'échangent un effet de marque lent entre les chaînes `` |
| draft | `tool.kb.mediator` | `` a control may sit between media and sales `` | `` une variable de contrôle se situe peut-être entre les médias et les ventes `` |
| draft | `tool.kb.wrong` | `` a model passes health and is still wrong `` | `` un modèle passe ses contrôles et se trompe quand même `` |
| draft | `tool.kb.demand` | `` a channel whose spend follows demand is over-credited `` | `` un canal dont les dépenses suivent la demande est surcrédité `` |
| draft | `tool.kb.readout` | `` an experiment readout measures more than the test `` | `` le résultat d'un test mesure plus que le test `` |
| draft | `tool.kb.flights` | `` flighted channels run in high-sales weeks `` | `` les canaux diffusés par vagues le sont pendant les semaines de fortes ventes `` |
| draft | `tool.kb.partial` | `` a short go-dark test captures only part of a carryover channel's effect `` | `` un test d'arrêt court ne capte qu'une partie de l'effet d'un canal à rémanence `` |
| draft | `tool.kb.markers` | `` indicator controls become per-region intercepts after scaling `` | `` des variables indicatrices deviennent des constantes par région après mise à l'échelle `` |
| draft | `tool.kb.stock_out` | `` an anomaly rule flags stock-out weeks `` | `` une règle d'anomalie signale les semaines de rupture de stock `` |
| draft | `tool.kb.placebo` | `` placebo error that depends on which windows were drawn `` | `` erreur placebo qui dépend des fenêtres tirées `` |
| draft | `tool.kb.wider` | `` a posterior wider than its prior `` | `` une loi a posteriori plus large que son a priori `` |
| draft | `tool.kb.override` | `` a prior can't override strong confounded evidence; add the experiment as a likelihood `` | `` un a priori ne peut pas l'emporter sur des données fortes mais confondues ; ajoutez le test comme vraisemblance `` |
| draft | `tool.kb.share` | `` effect priors that allow media an implausible share of the outcome `` | `` des a priori d'effet qui laissent aux médias une part peu plausible du résultat `` |
| draft | `tool.kb.share_before` | `` effect priors that imply media is most of revenue ``<br>the same finding in a grades file from before 0.12.4 | `` des a priori d'effet qui attribuent aux médias l'essentiel du chiffre d'affaires `` |
| draft | `tool.kb.raw` | `` controls in raw units act as a second intercept `` | `` des variables de contrôle en unités brutes agissent comme une seconde constante `` |
| draft | `tool.kb.chains` | `` high R-hat: a stuck chain or competing modes `` | `` R-hat élevé : une chaîne bloquée ou des modes concurrents `` |
| draft | `tool.kb.pair` | `` VIF passes while a pair of channels can't be separated `` | `` le VIF est accepté alors que deux canaux ne peuvent pas être séparés `` |
| draft | `tool.why.no_holdout` | `` the export has no holdout ``<br>a reason, after a colon | `` l'export n'a pas de période de test `` |
| draft | `tool.why.no_interval` | `` the export has no holdout predictive interval ``<br>a reason, after a colon | `` l'export n'a pas d'intervalle prédictif hors échantillon `` |
| draft | `tool.why.no_status` | `` no sampler status ``<br>a reason, after a colon | `` pas de statut d'échantillonneur `` |
| draft | `tool.why.other_outcome` | `` it measured another outcome than the model explains ``<br>it: a test; a reason, after a colon | `` il a mesuré un autre résultat que celui expliqué par le modèle `` |
| draft | `tool.why.other_currency` | `` it is in another currency than the model ``<br>it: a test; a reason, after a colon | `` il est dans une autre devise que le modèle `` |
| draft | `tool.why.methods_disagree` | `` its two analysis methods disagree ``<br>its: a test's; a reason, after a colon | `` ses deux méthodes d'analyse se contredisent `` |
| draft | `tool.why.failed_checks` | `` its analysis failed its own checks ``<br>its: a test's; a reason, after a colon | `` son analyse a échoué à ses propres vérifications `` |
| draft | `tool.ev.no_sampler` | `` Robyn reports no sampler diagnostics `` | `` Robyn ne donne pas de diagnostics d'échantillonneur `` |
| draft | `tool.ev.rhat` | `` R-hat {value} `` | `` R-hat {value} `` |
| draft | `tool.ev.no_divergent` | `` no divergent draws `` | `` aucun tirage divergent `` |
| draft | `tool.ev.divergent` | `` {n} divergent {some, select, one {draw} other {draws}} `` | `` {n} {some, select, one {tirage divergent} other {tirages divergents}} `` |
| draft | `tool.ev.holdout` | `` holdout: {why} `` | `` hors échantillon : {why} `` |
| draft | `tool.ev.not_assessed` | `` not assessed: {why} `` | `` non évalué : {why} `` |
| draft | `tool.ev.covered` | `` {n} of {of} weeks covered `` | `` {n} semaines couvertes sur {of} `` |
| draft | `tool.ev.few` | `` {n} of {of} weeks covered: too few for a 90% interval `` | `` {n} semaines couvertes sur {of} : trop peu pour un intervalle à 90 % `` |
| draft | `tool.ev.many` | `` {n} of {of} weeks covered: too many for a 90% interval `` | `` {n} semaines couvertes sur {of} : trop pour un intervalle à 90 % `` |
| draft | `tool.ev.wmape` | `` holdout WMAPE {value} against in-sample {median} (limit {limit}, or {share}) `` | `` WMAPE hors échantillon {value}, contre {median} dans l'échantillon (limite {limit}, ou {share}) `` |
| draft | `tool.ev.wmape_train_only` | `` holdout WMAPE {value} against in-sample {median} (limit {limit}, or {share}) (labelled holdout: Not a clean holdout. Train-only KPI scaling applied: no held-out revenue in the KPI scaling. Meridian's total-KPI prior inputs still use every week.) `` | `` WMAPE hors échantillon {value}, contre {median} dans l'échantillon (limite {limit}, ou {share}) (période de test signalée : Test non étanche. Mise à l'échelle du KPI sur les seules semaines d'apprentissage : aucun chiffre d'affaires mis de côté n'y entre. Les entrées des a priori de Meridian fondées sur le KPI total utilisent encore toutes les semaines.) `` |
| draft | `tool.ev.media_share` | `` the priors put media at {lo} to {hi} of the outcome `` | `` les a priori situent les médias entre {lo} et {hi} du résultat `` |
| draft | `tool.ev.always` | `` on air every week `` | `` diffusion chaque semaine `` |
| draft | `tool.ev.on_air` | `` on air in {share} of weeks `` | `` diffusion dans {share} des semaines `` |
| draft | `tool.ev.varies_week` | `` spend varies {share} from week to week while on air `` | `` les dépenses varient de {share} d'une semaine de diffusion à l'autre `` |
| draft | `tool.ev.varies` | `` spend varies {share} within a region `` | `` les dépenses varient de {share} au sein d'une région `` |
| draft | `tool.ev.moves_with` | `` moves with {names} `` | `` évolue avec {names} `` |
| draft | `tool.ev.narrowed` | `` the data narrowed the starting range by {share} `` | `` les données ont resserré l'intervalle de départ de {share} `` |
| draft | `tool.ev.not_narrowed` | `` the posterior is no narrower than the starting range (contraction {value}) `` | `` la loi a posteriori n'est pas plus étroite que l'intervalle de départ (contraction {value}) `` |
| draft | `tool.ev.no_narrowing` | `` narrowing not measured ({why}) `` | `` resserrement non mesuré ({why}) `` |
| draft | `tool.ev.no_prior` | `` Robyn has no prior `` | `` Robyn n'a pas d'a priori `` |
| draft | `tool.ev.no_prior_draws` | `` no prior ROI draws in this export `` | `` aucun tirage a priori du ROI dans cet export `` |
| draft | `tool.ev.levels` | `` too few spend levels to trace the curve, so the curve grade is one step lower `` | `` trop peu de niveaux de dépenses pour tracer la courbe : son niveau est donc abaissé d'un cran `` |
| draft | `tool.ev.test` | `` test {id}: measured {value} (se {se}), the model predicted {lo} to {hi} `` | `` test {id} : {value} mesuré (erreur type {se}), le modèle prédisait {lo} à {hi} `` |
| draft | `tool.ev.range_decided` | `` only the test's own range, wider than its error suggests, stops it contradicting the model `` | `` seul l'intervalle propre au test, plus large que ne le suggère son erreur, l'empêche de contredire le modèle `` |
| draft | `tool.ev.test_range` | `` test {id}: measured {value} (se {se}, 90% range {lo} to {hi}), the model predicted {lo2} to {hi2} `` | `` test {id} : {value} mesuré (erreur type {se}, intervalle à 90 % de {lo} à {hi}), le modèle prédisait {lo2} à {hi2} `` |
| draft | `tool.ev.test_cant_count` | `` test {id} can't count: {why} `` | `` le test {id} ne peut pas compter : {why} `` |
| draft | `tool.ev.no_test` | `` no experiment on the channel `` | `` aucun test sur ce canal `` |
| draft | `tool.ev.no_test_excluded` | `` no experiment on the channel (excluded from calibration: {ids}) `` | `` aucun test sur ce canal (exclus de la calibration : {ids}) `` |
| draft | `tool.ev.planned` | `` no experiment result on the channel: {ids} planned, no result yet `` | `` aucun résultat de test sur ce canal : {ids} prévu, sans résultat pour l'instant `` |
| draft | `tool.ev.not_run` | `` not run ``<br>after a model's name and a colon: its prior sensitivity refits; in the grades file, not on a page yet | `` non effectué `` |
| draft | `tool.ev.sensitivity_not_run` | `` prior sensitivity not run ``<br>in the grades file, not on a page yet | `` sensibilité aux a priori non testée `` |
| draft | `tool.sample.long_test` | `` The next step is a geo test, but not a short one: on this data even {n} weeks would probably not settle it ({value} assurance; the target is {level}). ``<br>about paid search in the bundled sample; assurance: the chance of a clear answer; in the tools' answers, not on a page yet | `` La prochaine étape est un test géographique, mais pas un test court : avec ces données, même {n} semaines ne suffiraient probablement pas à trancher ({value} de chances d'obtenir une réponse nette ; l'objectif est de {level}). `` |
| draft | `tool.fix.prior` | `` Run a geo test on {name}: its return depends more on the model's starting assumption than on the data. `` | `` Lancer un test géographique sur {name} : son rendement dépend plus de l'hypothèse de départ du modèle que des données. `` |
| draft | `tool.fix.set_aside` | `` Settle the set-aside test (re-read or rerun it), or run a new geo test on {name}. `` | `` Trancher sur le test écarté (le relire ou le relancer), ou lancer un nouveau test géographique sur {name}. `` |
| draft | `tool.fix.none` | `` None needed. `` | `` Rien à faire. `` |
| draft | `tool.fix.test` | `` Run a geo test on {name}. `` | `` Lancer un test géographique sur {name}. `` |
| draft | `tool.fix.vary_time` | `` Vary its spend more over time, or run a test. `` | `` Faire varier davantage ses dépenses dans le temps, ou lancer un test. `` |
| draft | `tool.fix.vary` | `` Vary its spend more (by region or over time), or run a test. `` | `` Faire varier davantage ses dépenses (par région ou dans le temps), ou lancer un test. `` |
| draft | `tool.fix.proxy` | `` Add a demand proxy, or run a test. `` | `` Ajouter un indicateur de la demande, ou lancer un test. `` |
| draft | `tool.fix.data` | `` Fix the data and refit the models. `` | `` Corriger les données et réajuster les modèles. `` |
| draft | `tool.fix.second` | `` Fit a second engine on the same data. `` | `` Ajuster un deuxième moteur sur les mêmes données. `` |
| draft | `tool.fix.second_spend` | `` Fit a second engine on the same data first. Varying spend more, or a test, then helps with the spend problem. `` | `` Ajuster d'abord un deuxième moteur sur les mêmes données. Faire varier davantage les dépenses, ou lancer un test, aide ensuite à régler le problème de dépenses. `` |
| draft | `tool.fix.settle` | `` A geo test settles which is closer. `` | `` Un test géographique détermine lequel est le plus proche. `` |
| draft | `tool.fix.also` | `` Also needed: {then} ``<br>after a first step; the second step is a full sentence | `` À faire aussi : {then} `` |
| draft | `tool.answer.no_test` | `` None ``<br>answers: Has a test confirmed it? Followed by a colon and the reason, as in None: no test recorded | `` Aucun `` |
| draft | `tool.plan.mean` | `` greedy marginal allocation + pairwise rebalancing on point-estimate curves ``<br>how the optimiser searched, after: Method: | `` allocation marginale gloutonne, puis rééquilibrage par paires, sur les courbes d'estimation ponctuelle `` |
| draft | `tool.plan.p10` | `` pairwise moves maximising the 10th percentile of total outcome; scored on {n} {noun, select, draws {posterior draws} other {models}}; step from 1/{lo} to 1/{hi} of the budget ``<br>how the optimiser searched, after: Method: | `` mouvements par paires maximisant le 10e centile du résultat total ; évalués sur {n} {noun, select, draws {tirages a posteriori} other {modèles}} ; pas de 1/{lo} à 1/{hi} du budget `` |
| draft | `tool.fix.off_peak` | `` Run flights in off-peak weeks, or run a test. `` | `` Diffuser des vagues hors des semaines de pointe, ou lancer un test. `` |
| draft | `tool.fix.setup` | `` Review the model's setup and refit it. `` | `` Revoir la configuration du modèle et le réajuster. `` |
| draft | `tool.fix.start` | `` Refit the model with starting assumptions based on each channel's return. `` | `` Réajuster le modèle avec des hypothèses de départ fondées sur le rendement de chaque canal. `` |
| draft | `tool.fix.none_yet` | `` None yet. ``<br>in place of a fix or a step: nothing raises the grade yet; the next sentence says why | `` Aucune pour l'instant. `` |
| draft | `tool.fix.start_kept` | `` The model already has the recommended starting assumptions, and at this level of media spend they don't pass this check. `` | `` Le modèle a déjà les hypothèses de départ recommandées et, à ce niveau de dépenses médias, elles ne passent pas cette vérification. `` |
| draft | `tool.fix.start_either` | `` At this level of media spend, the recommended starting assumptions don't pass this check either. `` | `` À ce niveau de dépenses médias, les hypothèses de départ recommandées ne passent pas non plus cette vérification. `` |
| draft | `tool.fix.start_count` | `` There are no recommended starting assumptions for a count, such as orders. `` | `` Il n'y a pas encore d'hypothèses de départ recommandées pour une quantité, comme des commandes. `` |
| draft | `tool.fix.design` | `` Check the test's design, then rerun it. `` | `` Vérifier la conception du test, puis le relancer. `` |
| draft | `tool.fix.recalibrate` | `` Recalibrate on the test, or refit, before using this figure. `` | `` Recalibrer sur le test, ou réajuster, avant d'utiliser ce chiffre. `` |
| draft | `tool.fix.refit_first` | `` Fix or refit the model before comparing it. `` | `` Corriger ou réajuster le modèle avant de le comparer. `` |
| draft | `tool.fix.rerun_health` | `` Rerun the model's health checks. `` | `` Relancer les contrôles de fiabilité du modèle. `` |
| draft | `tool.fix.same_file` | `` Fit the models on the same data file. `` | `` Ajuster les modèles sur le même fichier de données. `` |
| draft | `tool.fix.convergence` | `` Check the model's convergence before relying on it. `` | `` Vérifier la convergence du modèle avant de s'y fier. `` |
| draft | `tool.fix.baseline` | `` Review the model's baseline and controls, then refit. `` | `` Revoir le niveau de base et les variables de contrôle du modèle, puis le réajuster. `` |
| draft | `tool.fix.backtest` | `` Refit with the last weeks held out (a backtest). `` | `` Réajuster en mettant de côté les dernières semaines (backtest). `` |
| draft | `tool.fix.refit_uncalibrated` | `` Fit the uncalibrated model again with this channel. `` | `` Ajuster à nouveau le modèle non calibré, avec ce canal. `` |
| draft | `tool.fix.beside` | `` Grade it beside the fit made before calibration. `` | `` L'évaluer à côté de l'ajustement fait avant la calibration. `` |
| draft | `tool.fix.bayesian` | `` Fit a Bayesian engine for ranges. `` | `` Ajuster un moteur bayésien pour obtenir des intervalles. `` |
| draft | `tool.fix.model` | `` Fix or refit the model before using it. `` | `` Corriger ou réajuster le modèle avant de l'utiliser. `` |
| draft | `tool.fix.bring_back` | `` Bring the engine back once its reason no longer holds, or run a test. `` | `` Réintégrer le moteur quand la raison de son exclusion aura disparu, ou lancer un test. `` |
| draft | `tool.fix.clean` | `` Rerun the test with a clean design to confirm it. `` | `` Relancer le test avec une conception saine pour le confirmer. `` |
| draft | `tool.fix.precise` | `` Rerun the test for longer, in more regions or with a bigger spend change. `` | `` Relancer le test plus longtemps, dans plus de régions ou avec un changement de dépenses plus fort. `` |
| draft | `tool.fix.calibrate` | `` Calibrate the model on this test. `` | `` Calibrer le modèle sur ce test. `` |
| draft | `tool.fix.longer` | `` Refit with longer sampling. `` | `` Réajuster avec un échantillonnage plus long. `` |
| draft | `tool.fix.regions` | `` Refit the model with version 0.12.3 or later. `` | `` Réajuster le modèle avec la version 0.12.3 ou une version ultérieure. `` |
| draft | `tool.fix.tuning` | `` Refit with more tuning before using this model. `` | `` Réajuster avec plus de réglage (tuning) avant d'utiliser ce modèle. `` |
| draft | `tool.fix.swap` | `` Refit with more tuning, or a tighter prior on the channels that swap. `` | `` Réajuster avec plus de réglage (tuning), ou un a priori plus serré sur les canaux qui s'échangent leurs effets. `` |
| draft | `tool.fix.reexport` | `` Re-export the model with its prior draws, so the narrowing can be measured. `` | `` Réexporter le modèle avec ses tirages a priori, pour mesurer le resserrement. `` |
| draft | `tool.fix.reason` | `` Bring it back once the reason no longer holds. `` | `` Le réintégrer quand la raison de son exclusion aura disparu. `` |
| draft | `tool.fix.analyse` | `` Analyse the test when it ends. `` | `` Analyser le test quand il sera terminé. `` |
| draft | `tool.reason.prior` | `` prior knowledge ``<br>tool.reason.*: what set a grade, after dash.set_by | `` connaissances préalables `` |
| draft | `tool.reason.agreement` | `` model agreement `` | `` accord entre modèles `` |
| draft | `tool.reason.test` | `` a test result `` | `` un résultat de test `` |
| draft | `tool.reason.convergence` | `` convergence `` | `` convergence `` |
| draft | `tool.reason.identifiability` | `` identifiability ``<br>whether the data can separate the channel's effect | `` identifiabilité `` |
| draft | `tool.reason.ident_prior` | `` identifiability: prior part `` | `` identifiabilité : part de l'a priori `` |
| draft | `tool.reason.ident_prior_unknown` | `` identifiability: prior part not assessed `` | `` identifiabilité : part de l'a priori non évaluée `` |
| draft | `tool.reason.contradicts` | `` a validated experiment contradicts the model `` | `` un test validé contredit le modèle `` |
| draft | `tool.reason.blind_spot` | `` a shared blind spot `` | `` un angle mort commun `` |
| draft | `tool.reason.no_test` | `` no experiment backing `` | `` aucun test à l'appui `` |
| draft | `tool.reason.same_engine` | `` agreement not assessed: the healthy models are fits of one engine `` | `` accord non évalué : les modèles fiables viennent tous d'un seul moteur `` |
| draft | `tool.reason.one` | `` agreement not assessed: one healthy engine `` | `` accord non évalué : un seul moteur fiable `` |
| draft | `tool.reason.failed` | `` agreement not assessed: the model failed health `` | `` accord non évalué : le modèle n'a pas passé ses contrôles de fiabilité `` |
| draft | `tool.reason.convergence_unknown` | `` convergence not assessed: {why} `` | `` convergence non évaluée : {why} `` |
| draft | `tool.reason.predictive` | `` the predictive check failed `` | `` le contrôle prédictif a échoué `` |
| draft | `tool.reason.no_predictive` | `` predictive check not assessed: {why} `` | `` contrôle prédictif non évalué : {why} `` |
| draft | `tool.reason.model_failed` | `` the model failed health `` | `` le modèle n'a pas passé ses contrôles de fiabilité `` |
| draft | `tool.reason.nothing` | `` no component assessed `` | `` aucune composante évaluée `` |
| draft | `tool.no_model` | `` Not graded: no model passes health `` | `` Sans niveau : aucun modèle ne passe les contrôles de fiabilité `` |
| draft | `tool.creative.own` | `` Not estimated on its own ({why}): its effect is what its attributes predict. `` | `` Pas d'estimation séparée ({why}) : son effet est celui que prédisent ses attributs. `` |
| draft | `tool.creative.more` | `` More effective than its channel's average creative. `` | `` Plus efficace que la création moyenne de son canal. `` |
| draft | `tool.creative.less` | `` Less effective than its channel's average creative. `` | `` Moins efficace que la création moyenne de son canal. `` |
| draft | `tool.creative.same` | `` Can't be told apart from its channel's average creative. `` | `` Impossible à distinguer de la création moyenne de son canal. `` |
| draft | `tool.creative.share` | `` only {share} of {name} spend (below {limit}) `` | `` seulement {share} des dépenses {name} (sous {limit}) `` |
| draft | `tool.creative.weeks` | `` active in {n} weeks (fewer than {limit}) `` | `` active pendant {n} semaines (moins de {limit}) `` |
| draft | `tool.creative.moves` | `` spend moves with {id} (correlation above {limit}) `` | `` ses dépenses évoluent avec {id} (corrélation supérieure à {limit}) `` |
| draft | `tool.creative.how` | `` relative_effect is a creative's effect per unit of spend against its channel's spend-weighted average (1 = average; 1.2 = 20% more effective). Attribute effects compare a level with the reference level, within channels. Intervals are {level} credible intervals. `` | `` relative_effect est l'effet d'une création par unité dépensée, par rapport à la moyenne de son canal pondérée par les dépenses (1 = moyenne ; 1,2 = 20 % plus efficace). Les effets des attributs comparent une modalité à la modalité de référence, au sein des canaux. Les intervalles sont des intervalles de crédibilité à {level}. `` |
| draft | `tool.bench.better` | `` {model} predicts held-out weeks {share} more accurately than {what, select, controls {a forecast using the same controls but no media} other {a forecast with no media}} (holdout MAPE {lo} vs {hi}). `` | `` {model} prédit les semaines mises de côté avec {share} de précision en plus par rapport à {what, select, controls {une prévision utilisant les mêmes variables de contrôle mais sans médias} other {une prévision sans médias}} (MAPE hors échantillon {lo} vs {hi}). `` |
| draft | `tool.bench.same` | `` {model} predicts held-out weeks no more accurately than {what, select, controls {a forecast using the same controls but no media} other {a forecast with no media}} (holdout MAPE {lo} vs {hi}): its media effects add little to the fit. Treat its channel results with caution. `` | `` {model} ne prédit pas les semaines mises de côté avec plus de précision {what, select, controls {qu'une prévision utilisant les mêmes variables de contrôle mais sans médias} other {qu'une prévision sans médias}} (MAPE hors échantillon {lo} vs {hi}) : ses effets média apportent peu à l'ajustement. Lisez ses résultats par canal avec prudence. `` |
| draft | `tool.bench.worse` | `` {model} predicts held-out weeks {share} less accurately than {what, select, controls {a forecast using the same controls but no media} other {a forecast with no media}} (holdout MAPE {lo} vs {hi}). Its media effects are not helping it predict: don't rely on its channel results until that's explained. `` | `` {model} prédit les semaines mises de côté avec {share} de précision en moins par rapport à {what, select, controls {une prévision utilisant les mêmes variables de contrôle mais sans médias} other {une prévision sans médias}} (MAPE hors échantillon {lo} vs {hi}). Ses effets média ne l'aident pas à prédire : ne vous fiez pas à ses résultats par canal tant que ce n'est pas expliqué. `` |
| draft | `tool.bench.no_window` | `` {model} has no date holdout window, so it can't be set against the no-media forecast. `` | `` {model} n'a pas de période de test datée : il ne peut donc pas être confronté à la prévision sans médias. `` |
| draft | `tool.bench.also` | `` Other evidence, not part of the verdicts ``<br>a heading before a colon, inside a paragraph | `` Autres éléments, hors verdicts `` |
| draft | `tool.bench.beaten` | `` Against {forecast}'s no-media forecast, {models} {models_n, plural, one {predicts} other {predict}} held-out weeks better ({items} lower MAPE) ``<br>items: each model and its share, "Meridian 38%" | `` face à la prévision sans médias ({forecast}), {models} {models_n, plural, one {prédit} other {prédisent}} mieux les semaines mises de côté (MAPE réduite de : {items}) `` |
| draft | `tool.bench.unbeaten` | `` {models} {models_n, plural, one {does} other {do}} not beat {forecast}'s no-media forecast `` | `` {models} {models_n, plural, one {ne fait} other {ne font}} pas mieux que la prévision sans médias ({forecast}) `` |
| draft | `tool.bench.summed` | `` The {n} geos in {id} were summed (outcome) and averaged (controls) into one national series. `` | `` Les {n} zones de {id} ont été additionnées (résultat) et moyennées (variables de contrôle) en une seule série nationale. `` |
| draft | `tool.bench.not_seasonal` | `` Non-seasonal: {n} training weeks is less than two full years ({limit}), too few to estimate yearly seasonality. `` | `` Non saisonnier : {n} semaines d'ajustement font moins de deux années complètes ({limit}), trop peu pour estimer une saisonnalité annuelle. `` |
| draft | `tool.bench.arimax` | `` {engine} on {columns}, no media ``<br>a forecast model and the columns it reads | `` {engine} sur {columns}, sans médias `` |
| draft | `tool.bench.arima` | `` {engine}, outcome only ``<br>a forecast model that reads only the outcome | `` {engine}, résultat seul `` |
| draft | `tool.mta.causal` | `` MTA is correlational: it credits the touchpoints on converting paths, not the conversions a channel caused, so it can't separate a channel's effect from who it reaches. `` | `` La MTA est corrélationnelle : elle crédite les points de contact des parcours qui convertissent, et non les conversions causées par un canal ; elle ne peut donc pas séparer l'effet d'un canal du public qu'il touche. `` |
| draft | `tool.mta.lower` | `` MTA over-credits lower-funnel channels such as search, which sit close to the conversion, and under-credits upper-funnel ones that start the journey. `` | `` La MTA surcrédite les canaux de bas de funnel comme la recherche, proches de la conversion, et sous-crédite ceux de haut de funnel, qui démarrent le parcours. `` |
| draft | `tool.mta.offline` | `` MTA can't see offline media (TV, radio, out of home) or untracked touchpoints, so those channels are not measurable by MTA, which is not the same as having no effect. `` | `` La MTA ne voit ni les médias hors ligne (TV, radio, affichage) ni les points de contact non suivis : ces canaux ne sont donc pas mesurables par la MTA, ce qui ne veut pas dire qu'ils n'ont pas d'effet. `` |
| draft | `tool.synthetic` | `` synthetic ({engine} export format) ``<br>made-up data, in the software's format | `` synthétique (format d'export {engine}) `` |
| draft | `tool.outcome.revenue` | `` revenue ``<br>tool.outcome.*: what the models explain, mid-sentence | `` chiffre d'affaires `` |
| draft | `tool.outcome.sales` | `` sales `` | `` ventes `` |
| draft | `tool.outcome.conversions` | `` conversions `` | `` conversions `` |
| draft | `tool.outcome.orders` | `` orders `` | `` commandes `` |
