import operator
from difflib import SequenceMatcher
import json
import logging, sys


def reconcile_position(raw_position):
    # run through classifier. RASA?
    # sort positions by highest score
    #
    # if highest score is above X for a particular position
    #     return reconciled_position
    # else
    #     reconciled_position = False
    # TODO: Lane needs to build a function to reconcile raw positions with positions in our db

    reconciled_position = False

    # Fallback method using SequenceMatcher : https://docs.python.org/3/library/difflib.html

    if not reconciled_position:
        with open("resources/positions.json", 'r', encoding='utf-8') as f:
            data = json.load(f)
            all_jobs = list(data.keys())
            scores = []
            for i in all_jobs:
                # remove hyphens
                position_cleaned = i.replace("-", " ")
                ratio = SequenceMatcher(None, position_cleaned, raw_position).ratio()
                scores.append([i, ratio])

            scores_sorted = scores.sort(key=operator.itemgetter(1), reverse=True)

            threshold = 0.8

            if scores_sorted[0] >= threshold:
                reconciled_position = threshold
            else:
                pass

    return reconciled_position
