# TODO: fill_context_plists.py in Betrieb nehmen

## 1. Project Access Token pro Editions-Repo anlegen (einmalig, Pflicht)

**Warum?** Der CI-Job `fill-context-plists` ändert `Bandkontext/context_<id>.json` und muss diese Änderung
zurück ins Repo committen und pushen. Das Standard-Token eines CI-Jobs (`CI_JOB_TOKEN`) darf in GitLab nicht ins
eigene Repo pushen. Der Job braucht deshalb ein eigenes Token mit Schreibrecht. Fehlt es, schlägt der Push fehl,
und die `auto`-Einträge landen nie im Repo. Die Pipeline selbst läuft dann trotzdem mit der aktualisierten
JSON als Artifact weiter.

**Schritte** (im Editions-Repo in GitLab, z. B. `b1-6_violinkonzert`):

1. _Settings → Access Tokens → Add new token_
   - Name: z. B. `context-plists-bot`. Unter diesem Namen erscheinen die Bot-Commits.
   - Rolle: **Developer**. Dürfen auf `main`/`dev` nur Maintainer pushen
     (_Settings → Repository → Protected branches_), ist **Maintainer** nötig.
   - Scope: nur **`write_repository`**
   - Ablaufdatum: setzen und sich notieren. Nach Ablauf schlägt der Push fehl, das Token muss dann erneuert werden.
2. _Settings → CI/CD → Variables → Add variable_
   - Key: **`CONTEXT_PUSH_TOKEN`**, Value: das Token
   - **Masked** (damit es nicht im Job-Log erscheint) und **Protected** (nur für geschützte Branches verfügbar)
   - Damit eine Protected-Variable ankommt, müssen `dev` und `main` _protected branches_ sein.
3. Prüfen: auf `dev` pushen. Im Job-Log von `fill-context-plists` steht danach entweder
   `context JSON unchanged` oder ein erfolgreicher Push. Der Bot-Commit
   `Update auto plists in context JSON [skip ci]` startet **keine** neue Pipeline.

### Warum entsteht keine Endlosschleife?

- Der Bot pusht mit `git push -o ci.skip`, und die Commit-Message enthält `[skip ci]`. GitLab startet für diesen
  Push keine Pipeline.
- Committet wird nur, wenn sich die JSON tatsächlich geändert hat. Ein erneuter Lauf auf demselben Stand ändert
  nichts.
- Hat zwischenzeitlich jemand anderes auf den Branch gepusht, wird der Bot-Push abgelehnt. Der Job endet dann
  trotzdem erfolgreich, weil die Pipeline dieses neueren Pushs die Aktualisierung übernimmt.

## 3. Konkordanz-XML: Edition als Source eintragen (Pflicht)

Das Skript findet die Connections einer Seite über die **Takt-IDs der vertakteten Edition**. Dafür muss in jeder
`<connection>` der Konkordanz-XML ein `<source>` mit `source-target="#<Wurzel-xml:id der Vertaktung_*.xml>"`
stehen. Bei b1-6 ist das noch nicht der Fall. Bis dahin gibt das Skript für jeden Takt eine Warnung aus, und
`plists.auto.all` bleibt leer.
→ `korngold_scripts/xquery/generateConcXML.xquery` entsprechend anpassen (die Edition als Quelle mit aufnehmen).

## 4. Weitere offene Punkte

- [ ] `Bandkontext/context_b1-6.json` im Editions-Repo anlegen. Es gibt bisher nur die generierte `b1-6.map`.
- [ ] Den Job `fill-context-plists` in die `.gitlab-ci.yml` der übrigen Editions-Repos übernehmen (Vorlage: b1-6).
- [ ] Die Connection-XML für Edirom aus `plists` erzeugen (auto + manual, Sprachen `all`/`de`/`en`). Dafür ist
      noch zu klären, wie `auto` und `manual` kombiniert werden und wie die Dateinamen in
      `xmldb:exist:///db/apps/edirom-content/<volSlug>/sources/<Datei>.xml#…` umgesetzt werden. Der Job dafür
      sollte die JSON per `needs: [{job: fill-context-plists, artifacts: true}]` beziehen.
- [ ] `generateConcXML.xquery` schreibt mehrere IDs in einem `measure/@target` als `"#a b"`, also nur mit einem
      `#` vor der ersten ID. Das Skript kommt damit zurecht, sauberer wäre aber `"#a #b"`.
