import json
import logging, sys


def get_resources_for_skill(resume, job_description):
    with open('resources/skills.json', 'r', encoding='utf-8') as f:
        data = json.load(f)

    list_of_available_skills = list(data.keys())
    skills_to_search_resume = []

    for i in list_of_available_skills:
        if i in job_description:
            skills_to_search_resume.append(i)

    skills_in_resume = resume["skills"]
    skills_to_acquire = []

    for i in skills_to_search_resume:
        if i not in skills_in_resume:
            skills_to_acquire.append(i)

    resources = {}

    if skills_to_acquire:

        for i in skills_to_acquire:
            clean_skill = i.replace("-", " ")

            resources[clean_skill] = []

            resources[i].append({
                "title": data[i]["resource_1"]["title"],
                "link": data[i]["resource_1"]["link"]
            })

            resources[i].append({
                "title": data[i]["resource_2"]["title"],
                "link": data[i]["resource_2"]["link"]
            })

            resources[i].append({
                "title": data[i]["resource_3"]["title"],
                "link": data[i]["resource_3"]["link"]
            })

            resources[i].append({
                "title": data[i]["resource_4"]["title"],
                "link": data[i]["resource_4"]["link"]
            })

            resources[i].append({
                "title": data[i]["resource_5"]["title"],
                "link": data[i]["resource_5"]["link"]
            })

    else:

        skills_to_acquire = False

    return skills_to_acquire
