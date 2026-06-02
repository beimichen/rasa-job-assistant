
# OLD SCRIPT / NON-FUNCTIONAL SCRIPT - REQUIRES REWRITE!!!
#fetch latest resources for any list of skills using google api

from googleapiclient.discovery import build
import json
from pprint import pprint
import csv


def initialize_file():
    pass

def get_skills(skill_name, current_data):
    with open('skills.csv', newline='', encoding='utf8') as csvfile:
        reader = csv.DictReader(csvfile)
        for row in reader:
            skill = row[0]

    skill_resources = {
        "resource_1": {
            "title": "",
            "link": ""
        },
        "resource_2": {
            "title": "",
            "link": ""
        },
        "resource_3": {
            "title": "",
            "link": ""
        },
        "resource_4": {
            "title": "",
            "link": ""
        },
        "resource_5": {
            "title": "",
            "link": ""
        }
    }

    service = build("customsearch", "v1", developerKey="AIzaSyDE-AhfNBxkZ6DnNjxJ0X32qCpMoxYM0Uw")
    skill_name_lower = skill_name.lower()

    tag_line = "tutorial course"
    query = skill_name_lower + " " + tag_line
    res = service.cse().list(
        q=query,
        cx='010311130121525395952:ist-yg9bf_w',
        num=5,
        safe='off'
    ).execute()

    if not 'items' in res:
        print("None")
    else:
        print('success')

        new_res = json.dumps(res, indent=4, sort_keys=True)
        new_res_json_dict = json.loads(new_res)
        pprint.pprint(new_res_json_dict)

        result_links = []
        result_titles = []

        for i in new_res_json_dict["items"]:
            result_links.append(i["link"])
            result_titles.append(i["title"])

        print(new_res_json_dict)
        print(current_data["photoshop"])

        skill_resources["resource_1"]["title"] = result_titles[0]
        skill_resources["resource_1"]["link"] = result_links[0]

        skill_resources["resource_2"]["title"] = result_titles[1]
        skill_resources["resource_2"]["link"] = result_links[1]

        skill_resources["resource_3"]["title"] = result_titles[2]
        skill_resources["resource_3"]["link"] = result_links[2]

        skill_resources["resource_4"]["title"] = result_titles[3]
        skill_resources["resource_4"]["link"] = result_links[3]

        skill_resources["resource_5"]["title"] = result_titles[4]
        skill_resources["resource_5"]["link"] = result_links[4]

        pprint(skill_resources)

    return current_data


def write_new_json(data):
    file_name = "skills_new.json"
    with open(file_name, 'w') as new_json:
        # new_res = json.dumps(data, indent=4, sort_keys=True)
        # new_res_json_dict = json.loads(new_res)
        json.dump(data, new_json)
        new_json.close()


skill = "photoshop"

skills = ['photoshop', 'illustrator']

for i in skills:
    with open('skills.json', 'r', encoding='utf-8') as f:
        data = json.load(f)

    exists = False

    try:
        i == data[i]
        exists = True
    except:
        pass

    if exists == False:
        # data_fields_appended = add_skill(i, data)
        print(data)
        data_inputted = get_skills(i, data)
        write_new_json(data_inputted)
    else:
        print("already exists")