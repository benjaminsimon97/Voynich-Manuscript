#!/bin/sh
# Download the Aramaic and Hebrew passages used by search.py from Sefaria into a folder.
# The texts are not stored in this repository (Sefaria lists the Zohar edition's licence as unknown).
#     sh interpretation/zohar-key-search/fetch.sh /tmp/zohar-corpus
set -eu
mkdir -p "$1"
for ref in Zohar,_Bereshit Zohar,_Terumah Zohar,_Vayera Zohar,_Yitro Zohar,_Noach Zohar,_Emor \
           Recanati_on_the_Torah,_Bereshit Recanati_on_the_Torah,_Emor Recanati_on_the_Torah,_Noach \
           Recanati_on_the_Torah,_Terumah Gittin.67b-77b Onkelos_Genesis Onkelos_Exodus; do
    # Long sections sometimes time out on the first request, so retry.
    curl -fsS -m 90 --retry 5 --retry-delay 3 --retry-all-errors \
        "https://www.sefaria.org/api/v3/texts/$ref?version=source" -o "$1/$ref.json"
done
