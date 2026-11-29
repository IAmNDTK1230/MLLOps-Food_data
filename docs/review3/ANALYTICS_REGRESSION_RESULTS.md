# Analytics regression

Source/static/evidence only, no deployment. Baseline Gitdb961723, genuine checkout clean.

Focused semantic/UI/auth/SQL runs:168passed(initial6routerparaphrasefailures fixed),212passed,214passed; latest expanded run246passed/4skipped/11.51s in logs/review3/analytics-focused-final.xml. Diagnostic-only SQL failure-stage follow-up60passed/4.85s in analytics-trace-final.xml. No hidden productionfixture writes.
Full Linux networknone,readonlysource,1GB/2CPU:initial689passed/49skipped/4failed; fixed monthlyaverage/aggregatebreakdown regressions without weakeningexpectedtotals. Subsequent696passed/49skipped/48.39s. Latest698passed/49skipped/59.87s in logs/review3/analytics-regression-current.xml; diagnostic-only follow-up covered by60focused tests. Do not describe fixture regression as liveproductionintegration.
RuffPASS;Pythoncompile519/YAML14PASS;6ComposevariantsPASS;21changedsourcefiles plus12newanalyticsdocuments/results scanned(total33),0credentialpattern/configuredsecret findings. Remaining49skips include isolatedPG integration prerequisites; no liveQwen accuracy test. GenuineGit unchanged,no commits/push.

|Tests|Evidence/status|
|---|---|
|T01–T07,T19,T23|46questionSQL/Pythonoracle +8warehousepairs;PASS within statedscopes|
|T08–T09|Emptywindow/missingdomainNULL/invalidsentiment fixturesPASS|
|T10|FuturefixtureflagPASS;5081realhistoricalfuturedate rows readonlyobserved,provenanceincomplete|
|T11–T12|Fallbacksameplan/independentaggregates duplicate-sensitive fixturesPASS|
|T13|Destructive/multistatementASTrejectedPASS|
|T14|AmbiguousAZbranches rejectedPASS;not exhaustive allnames|
|T15–T16|Light/darkAAcontrast +AppTest/normalcartsourceassertPASS;pixelbrowserNOTTESTED|
|T17|Missing/wronginvitation403,validnonmutatingactivationPASS;operatorauthunchanged|
|T18|ExistingRAGfixturetests in fullregressionPASS;noindexrebuild/inference|
|T20|Samequery/differentdatewindow goldcasesPASS;no newresultcache|
|T21–T22|Emptyreferenceclassification/grain/polaritybeforeexecution,separateverificationbadgesPASS|
|T24–T25|Tracepath/scopes,failureclassification,secret/literalredaction/unauthorizedlookupPASS|

Commands from MAIN_ROOT:
.venv-ci/Scripts/python.exe -B -m pytest -q -p no:cacheprovider tests/test_analytics_semantic_repair.py tests/test_cross_plain_text.py tests/test_sales_semantic_plan.py tests/test_sales_planner_advanced.py tests/test_text_to_sql_semantics.py
.venv-ci/Scripts/python.exe -B -m scripts.review3.evaluate_analytics
.venv-ci/Scripts/ruff.exe check src app dags scripts tests experiments/scripts

Manualremaining:new backend/BI/Ordering image deployment requires ownerapproval; preserve acceptedrollbackimages/volumes. Then verify local8502normalcheckout(noinvitationfield),8502/?activate=1activation,both themes,cart/backendauth without submittingrealorders;BI8501Q01–Q08withvisiblefilters/requestID/operatortrace. No automatic deploy or actualbrowserPASSclaimed.
