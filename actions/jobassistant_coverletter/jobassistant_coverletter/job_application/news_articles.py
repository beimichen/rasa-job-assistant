from eventregistry import *
import logging, sys


def get_company_news_articles(company_name):
    APIKey = '14647ce2-2901-423e-bf0c-3b50c94ad290'

    success_line = "JobAssistant has found the following News Articles that could be of interest" + "\n"

    try:
        er = EventRegistry(apiKey=APIKey)
        q = QueryArticlesIter(conceptUri=er.getConceptUri(company_name.lower()), lang="eng")

        articles = []

        for art in q.execQuery(er, sortBy="date", maxItems=30):
            pair = [art["title"], art["url"]]
            articles.append(pair)

        first_five = articles[0:5]

        del articles[0:5]

        return success_line, first_five, articles

    except:

        return False
