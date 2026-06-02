import csv
from googleapiclient.discovery import build
import json
import logging, sys


def get_company_details(company_name):
    company_details = []

    with open('resources/company_data.csv', newline='', encoding='utf8') as csvfile:
        reader = csv.DictReader(csvfile)
        for row in reader:
            if company_name.lower() == row["name"].lower():

                date_founded = "DATE FOUNDED: " + row["founded_at"] + "\n"

                website = "WEBSITE: " + row["homepage_url"] + "\n"

                twitter = "TWITTER: " + row["twitter_username"] + "\n"

                description = "DESCRIPTION: " + row["overview"] + "\n"

                company_details.append([date_founded, website, twitter, description])

            else:
                pass

    collection = []

    if not company_details:
        print("using google")
        service = build("customsearch", "v1", developerKey="AIzaSyDE-AhfNBxkZ6DnNjxJ0X32qCpMoxYM0Uw")

        tag_line = "company information"
        query = company_name + " " + tag_line
        res = service.cse().list(
            q=query,
            cx='010311130121525395952:ist-yg9bf_w',
            num=5,
            safe='off'
        ).execute()

        if not 'items' in res:
            print("no results found")
        else:
            print('success')

            new_res = json.dumps(res, indent=4, sort_keys=True)
            new_res_json_dict = json.loads(new_res)

            result_links = []
            result_titles = []
            result_snippets = []

            for i in new_res_json_dict["items"]:
                result_links.append(i["link"])
                result_titles.append(i["title"])
                result_snippets.append(i["snippet"])

            zipped_results = zip(result_titles, result_links, result_snippets)
            list_output = list(zipped_results)

            for i in list_output:
                list_version = list(i)
                collection.append(list_version)
    else:
        pass

    if company_details:
        return ["internal", company_details]
    elif collection:
        return ["google", collection]
    else:
        return False