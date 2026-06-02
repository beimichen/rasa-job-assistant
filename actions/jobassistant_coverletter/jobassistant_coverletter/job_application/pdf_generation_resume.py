from reportlab.lib.enums import TA_JUSTIFY, TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Image
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus.flowables import HRFlowable
from reportlab.lib.units import inch

from ast import literal_eval
from difflib import SequenceMatcher
import operator
from datetime import datetime
import json
import os
import requests
import boto3

import time
import io
import botocore
import time
import logging, sys

from jobassistant_coverletter.jobassistant_coverletter.job_application.cover_letter import gen_version_number

s3 = boto3.resource('s3', region_name='us-west-2')
bucket = s3.Bucket('YOUR_S3_BUCKET')
industries = bucket.Object('industries.json')


def check_environment():
    try:
        environment = "https://YOUR_APP_HOST"
        admin = os.environ['admin']
        password = os.environ['password']
        return environment, admin, password
    except:
        environment = 'http://127.0.0.1:8000'
        admin = os.environ.get('DB_ADMIN','admin')
        password = os.environ.get('DB_PASSWORD','CHANGE_ME')
        return environment, admin, password


def resume_order(position, industry, experience):

    environment, admin, password = check_environment()

    if environment == "http://127.0.0.1:8000":
        with open('./jobassistant_coverletter/jobassistant_coverletter/job_application/resources/industries.json', 'r',
                  encoding='utf-8') as f:
            data = json.load(f)
    elif environment == "https://YOUR_APP_HOST":
        data = json.loads(industries.get()['Body'].read())

    included_past_positions = []

    # check if position has an industry that matches one of our "related industries", hence checking
    # whether it should be included in the resume

    for i in experience:

        industry_lookup = None

        try:
            industry_lookup = data[i["industry_name"]]

        except Exception as e:
            print(e)

        if industry_lookup:

            related_industries = industry_lookup["related_industries"]

            if industry in related_industries:
                included_past_positions.append([i["id"], i["position_name"]])

    # print(included_past_positions)

    list_of_similar_positions = []

    print(included_past_positions)

    if included_past_positions:

        for i in included_past_positions:
            i.append(SequenceMatcher(None, i[1], position).ratio())
            list_of_similar_positions.append(i)

    else:
        pass

    list_of_similar_positions.sort(key=operator.itemgetter(2), reverse=True)

    return list_of_similar_positions


def default_template_resume_pdf(resume, position_raw, industry, version):
    # Auth token for API calls

    environment, admin, password = check_environment()

    payload = {'username': admin, 'password': password}
    # payload = {'username': 'postgres', 'password': os.environ.get('DB_PASSWORD','CHANGE_ME')}
    # payload = {'username': os.environ.get('DB_ADMIN','admin'), 'password': os.environ.get('DB_PASSWORD','CHANGE_ME')}
    token_url = environment + "/cover-letter-api/api-token-auth/"

    r = requests.post(token_url, data=payload)
    token = r.text
    token = literal_eval(token)
    token = token["token"]

    headers = {'Authorization': 'Token ' + token}

    # API endpoints for creating tailored resume pdf components

    create_tailored_resume_personal_url = environment+ "/resume/create-tailored-personal/"
    create_tailored_resume_experience_url = environment + "/resume/create-tailored-experience/"
    create_tailored_resume_education_url = environment + "/resume/create-tailored-education/"
    create_tailored_resume_reference_url = environment + "/resume/create-tailored-reference/"

    def post_resume_experience(resume_data, experience_start_date, experience_end_date):

        resume_data = {
            "resume_id": version,
            "company": resume_data["company_name"],
            "position": resume_data["position_name"],
            "start_date": experience_start_date,
            "end_date": experience_end_date,
            "location": "",
            "position_description": resume_data["position_description"],
            "selected_accomplishment_1": resume_data["selected_accomplishment_1"],
            "selected_accomplishment_2": resume_data["selected_accomplishment_2"],
            "selected_accomplishment_3": resume_data["selected_accomplishment_3"],
        }

        requests.post(create_tailored_resume_experience_url, headers=headers, data=resume_data)

    def post_resume_personal(resume_data):

        resume_data = {
            "resume_id": version,
            "first_name": resume_data["first_name"],
            "middle_name": resume_data["middle_name"],
            "last_name": resume_data["last_name"],
            "address": resume_data["address"],
            "city": resume_data["city"],
            "state": resume_data["state"],
            "country": resume_data["country"],
            "zip_code": resume_data["zip_code"],
            "phone": resume_data["phone"],
            "skills": resume_data["skills_tags"],
            "tools": resume_data["tools_tags"],
            "languages": ""
        }

        requests.post(create_tailored_resume_personal_url, headers=headers, data=resume_data)

    def post_resume_education(resume_data, education_start_date, education_end_date):

        resume_data = {
            "resume_id": version,
            "degree": resume_data["degree"],
            "institution": resume_data["institution_name"],
            "start_date": education_start_date,
            "end_date": education_end_date,
        }

        requests.post(create_tailored_resume_education_url, headers=headers, data=resume_data)

    def post_resume_reference(resume_data):

        resume_data = {
            "resume_id": version,
            "first_name": resume_data["first_name"],
            "current_position": resume_data["current_position_name"],
            "phone": resume_data["phone"],
            "email": resume_data["email"],
        }

        requests.post(create_tailored_resume_reference_url, headers=headers, data=resume_data)

    # Initialize
    version = str(version)
    random_combo = gen_version_number(10)

    position = position_raw.replace(" ", "")

    full_filename = position + "_resume_version_" + version + "_" + str(random_combo) + ".pdf"

    stream = io.BytesIO()

    doc = SimpleDocTemplate(stream, pagesize=letter,
                            rightMargin=72, leftMargin=72,
                            topMargin=72, bottomMargin=40)
    Story = []

    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name='Justify', alignment=TA_JUSTIFY, leading=14))
    styles.add(ParagraphStyle(name='Center', alignment=TA_CENTER, leading=14))
    styles.add(ParagraphStyle(name='Left', alignment=TA_LEFT, leading=14))
    styles.add(ParagraphStyle(name='Right', alignment=TA_RIGHT, leading=14))
    styles.add(ParagraphStyle('Normal2', fontSize=14, leading=14))
    styles.add(ParagraphStyle('Bullet2', parent=styles['Bullet'], fontSize=14, leading=14))

    if resume:

        if resume["first_name"] == "None":
            first_name = ""
        elif resume["first_name"]:
            first_name = resume["first_name"]
        else:
            first_name = ""

        if resume["middle_name"] == "None":
            middle_name = ""
        elif resume["middle_name"]:
            middle_name = resume["middle_name"]
        else:
            middle_name = ""

        if resume["last_name"] == "None":
            last_name = ""
        elif resume["last_name"]:
            last_name = resume["last_name"]
        else:
            last_name = ""

        if all(i for i in [first_name, middle_name, last_name]):
            candidate_name = ' '.join([first_name, middle_name, last_name])
        elif all(i for i in [first_name, last_name]):
            candidate_name = ' '.join([first_name, last_name])
        elif first_name:
            candidate_name = first_name
        elif last_name:
            candidate_name = last_name
        else:
            candidate_name = "No name provided - please " \
                             "add a name in the resume tab under personal"

        # Header
        ptext = '<font size=18><b>{}</b></font>'.format(candidate_name)
        Story.append(Paragraph(ptext, styles["Center"]))

        Story.append(Spacer(1, 12))
        Story.append(Spacer(1, 12))

        if resume["address"]:
            ptext = '<font size=10>{}</font>'.format(resume["address"])
            Story.append(Paragraph(ptext, styles["Center"]))
        else:
            pass

        address_second_line = []

        if resume["city"]:
            address_second_line.append(resume["city"])
        else:
            pass

        if resume["state"]:
            address_second_line.append(resume["state"])
        else:
            pass

        if resume["zip_code"]:
            zip_code_str = str(resume["zip_code"])
            address_second_line.append(zip_code_str)
        else:
            pass

        ptext = '<font size=10>{}</font>'.format(', '.join(address_second_line))
        Story.append(Paragraph(ptext, styles["Center"]))

        if resume["country"]:
            ptext = '<font size=10>{}</font>'.format(resume["country"])
            Story.append(Paragraph(ptext, styles["Center"]))
        else:
            pass

        Story.append(Spacer(1, 12))

        if resume["phone"]:
            ptext = '<font size=10>P: {}</font>'.format(resume["phone"])
            Story.append(Paragraph(ptext, styles["Center"]))
        else:
            pass

        if resume["email"]:
            ptext = '<font size=10>E: {}</font>'.format(resume["email"])
            Story.append(Paragraph(ptext, styles["Center"]))
        else:
            pass

        Story.append(Spacer(1, 12))

        if resume["profile_summary"]:
            ptext = '<font size=11>{}</font>'.format(resume["profile_summary"])
            Story.append(Paragraph(ptext, styles["Center"]))
            Story.append(Spacer(1, 12))
        else:
            pass

        # line break
        Story.append(HRFlowable(width='100%', thickness=0.2))

        # Professional experience
        Story.append(Spacer(1, 12))
        ptext = '<font size=16><b>{}</b></font>'.format("PROFESSIONAL EXPERIENCE")
        Story.append(Paragraph(ptext, styles["Normal"]))
        Story.append(Spacer(1, 12))
        Story.append(Spacer(1, 12))

        if resume["experience"]:

            order = resume_order(position_raw, industry, resume["experience"])

            if order:

                for i in order:

                    for k in resume["experience"]:

                        if k["id"] == i[0]:

                            # Populating story list to later create the resume

                            ptext = '<font size=11><b>{}</b></font>'.format(k["company_name"])
                            Story.append(Paragraph(ptext, styles["Normal"]))

                            if k["work_start_date"]:
                                start_dmy = datetime.strptime(k["work_start_date"], '%Y-%m-%d')
                                start_date = str(start_dmy.year)
                            else:
                                start_date = ""

                            if k["work_end_date"]:
                                end_dmy = datetime.strptime(k["work_end_date"], '%Y-%m-%d')
                                end_date = str(end_dmy.year)
                            else:
                                end_date = ""

                            position_line = k["position_name"] + ", " + start_date + " - " + end_date

                            Story.append(Spacer(1, 5))

                            ptext = '<font size=11>{}</font>'.format(position_line)
                            Story.append(Paragraph(ptext, styles["Normal"]))

                            Story.append(Spacer(1, 12))

                            ptext = '<font size=11>{}</font>'.format(k["position_description"])
                            Story.append(Paragraph(ptext, styles["Normal2"]))

                            Story.append(Spacer(1, 12))

                            ptext = '<bullet>&bull;</bullet><font size=11>{}</font>'.format(
                                k["selected_accomplishment_1"])
                            Story.append(Paragraph(ptext, styles["Bullet2"]))
                            ptext = '<bullet>&bull;</bullet><font size=11>{}</font>'.format(
                                k["selected_accomplishment_2"])
                            Story.append(Paragraph(ptext, styles["Bullet2"]))
                            ptext = '<bullet>&bull;</bullet><font size=11>{}</font>'.format(
                                k["selected_accomplishment_3"])
                            Story.append(Paragraph(ptext, styles["Bullet2"]))

                            Story.append(Spacer(1, 12))
                            Story.append(Spacer(1, 12))

                            # Create data to post to API create endpoint

                            post_resume_experience(k, start_date, end_date)

                        else:
                            pass

            else:

                for i in resume["experience"]:
                    ptext = '<font size=11><b>{}</b></font>'.format(i["company_name"])
                    Story.append(Paragraph(ptext, styles["Normal"]))

                    if i["work_start_date"]:
                        start_dmy = datetime.strptime(i["work_start_date"], "%Y-%m-%d")
                        start_date = str(start_dmy.year)
                    else:
                        start_date = ""

                    if i["work_end_date"]:
                        end_dmy = datetime.strptime(i["work_end_date"], "%Y-%m-%d")
                        end_date = str(end_dmy.year)
                    else:
                        end_date = ""

                    position_line = i["position_name"] + ", " + start_date + " - " + end_date

                    Story.append(Spacer(1, 5))

                    ptext = '<font size=11>{}</font>'.format(position_line)
                    Story.append(Paragraph(ptext, styles["Normal"]))

                    Story.append(Spacer(1, 12))

                    ptext = '<font size=11>{}</font>'.format(i["position_description"])
                    Story.append(Paragraph(ptext, styles["Normal2"]))

                    Story.append(Spacer(1, 12))

                    ptext = '<bullet>&bull;</bullet><font size=11>{}</font>'.format(
                        i["selected_accomplishment_1"])
                    Story.append(Paragraph(ptext, styles["Bullet2"]))
                    ptext = '<bullet>&bull;</bullet><font size=11>{}</font>'.format(
                        i["selected_accomplishment_2"])
                    Story.append(Paragraph(ptext, styles["Bullet2"]))
                    ptext = '<bullet>&bull;</bullet><font size=11>{}</font>'.format(
                        i["selected_accomplishment_3"])
                    Story.append(Paragraph(ptext, styles["Bullet2"]))

                    Story.append(Spacer(1, 12))
                    Story.append(Spacer(1, 12))

                    post_resume_experience(i, start_date, end_date)

        else:
            pass

        # EDUCATION

        if resume["education"]:

            ptext = '<font size=16><b>{}</b></font>'.format("EDUCATION")
            Story.append(Paragraph(ptext, styles["Normal"]))

            Story.append(Spacer(1, 12))
            Story.append(Spacer(1, 12))

            if resume["education"]:
                for i in resume["education"]:
                    ptext = '<font size=11><b>{}</b></font>'.format(i["institution_name"])
                    Story.append(Paragraph(ptext, styles["Normal"]))

                    degree_start_dmy = datetime.strptime(i["education_start_date"], "%Y-%m-%d")
                    degree_start = str(degree_start_dmy.year)
                    degree_end_dmy = datetime.strptime(i["education_end_date"], "%Y-%m-%d")
                    degree_end = str(degree_end_dmy.year)

                    Story.append(Spacer(1, 5))

                    degree_line_full = i["degree"] + ", " + degree_start + " - " + degree_end
                    ptext = '<font size=11>{}</font>'.format(degree_line_full)
                    Story.append(Paragraph(ptext, styles["Normal"]))

                    Story.append(Spacer(1, 12))

                    post_resume_education(i, degree_start, degree_end)
            else:
                pass

            Story.append(Spacer(1, 12))
            Story.append(Spacer(1, 12))

        else:
            pass

        # SKILLS

        if resume["skills_tags"]:

            ptext = '<font size=16><b>{}</b></font>'.format("SKILLS")
            Story.append(Paragraph(ptext, styles["Normal"]))

            Story.append(Spacer(1, 12))
            Story.append(Spacer(1, 12))

            ptext = '<font size=11>{}</font>'.format(", ".join(resume["skills_tags"]))
            Story.append(Paragraph(ptext, styles["Normal2"]))

            Story.append(Spacer(1, 12))
            Story.append(Spacer(1, 12))

        else:
            pass

        # TOOLS

        try:

            if resume["tools_tags"]:

                ptext = '<font size=16><b>{}</b></font>'.format("TOOLS")
                Story.append(Paragraph(ptext, styles["Normal"]))

                Story.append(Spacer(1, 12))
                Story.append(Spacer(1, 12))

                ptext = '<font size=11>{}</font>'.format(", ".join(resume["tools_tags"]))
                Story.append(Paragraph(ptext, styles["Normal2"]))

                Story.append(Spacer(1, 12))
                Story.append(Spacer(1, 12))

            else:
                pass

        except:
            pass

        # LANGUAGES

        if resume["languages"]:

            ptext = '<font size=16><b>{}</b></font>'.format("LANGUAGES")
            Story.append(Paragraph(ptext, styles["Normal"]))

            Story.append(Spacer(1, 12))
            Story.append(Spacer(1, 12))

            for language_group in resume["languages"]:
                language_sentence = language_group['language'] + ": " + language_group['level'].lower().capitalize()
                ptext = '<font size=11>{}</font>'.format(language_sentence)
                Story.append(Paragraph(ptext, styles["Normal2"]))
                Story.append(Spacer(1, 4))

            Story.append(Spacer(1, 12))
            Story.append(Spacer(1, 12))
        else:
            pass

        # REFERENCES

        if resume["referees"]:

            ptext = '<font size=16><b>{}</b></font>'.format("REFERENCES")
            Story.append(Paragraph(ptext, styles["Normal"]))

            Story.append(Spacer(1, 12))
            Story.append(Spacer(1, 12))

            for i in resume["referees"]:

                if i["first_name"] and i["last_name"]:
                    full_name = i["first_name"] + " " + i["last_name"]
                    ptext = '<font size=11><b>{}</b></font>'.format(full_name)
                    Story.append(Paragraph(ptext, styles["Normal2"]))
                elif i["first_name"]:
                    ptext = '<font size=11><b>{}</b></font>'.format(i["first_name"])
                    Story.append(Paragraph(ptext, styles["Normal2"]))
                else:
                    pass

                if i["current_position_name"]:
                    ptext = '<font size=11>{}</font>'.format(i["current_position_name"])
                    Story.append(Paragraph(ptext, styles["Normal2"]))
                else:
                    pass

                if i["phone"]:
                    ptext = '<font size=11>Phone: {}</font>'.format(i["phone"])
                    Story.append(Paragraph(ptext, styles["Normal2"]))
                else:
                    pass

                if i["email"]:
                    ptext = '<font size=11>Email: {}</font>'.format(i["email"])
                    Story.append(Paragraph(ptext, styles["Normal2"]))
                else:
                    pass

                Story.append(Spacer(1, 12))

                post_resume_reference(i)

        else:
            pass

        post_resume_personal(resume)

        doc.build(Story)

        # upload to s3
        s3 = boto3.resource('s3')
        bucket_name = 'jobassistanttests3pdfupload'

        try:
            stream.seek(0)
            s3.Bucket(bucket_name).put_object(Key=full_filename, Body=stream)
            stream.close()
            # print("SUCCESS")
        except Exception as e:
            print("FAIL")
            print(e)

        bucket_location = boto3.client('s3').get_bucket_location(Bucket=bucket_name)
        object_url = "https://s3-{0}.amazonaws.com/{1}/{2}".format(
            bucket_location['LocationConstraint'],
            bucket_name,
            full_filename)
    else:
        object_url = None

    return object_url

# code for downloading:

# try:
#     s3.Bucket(bucket_name).download_file(filename, 'file2downloaded.pdf')
# except botocore.exceptions.ClientError as e:
#     if e.response['Error']['Code'] == "404":
#         print("The object does not exist.")
#     else:
#         raise
