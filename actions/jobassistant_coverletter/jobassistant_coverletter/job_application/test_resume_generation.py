import random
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


def resume_order_test(position, industry, experience):
    # with open('./jobassistant_coverletter/jobassistant_coverletter/job_application/resources/industries.json', 'r',
    #           encoding='utf-8') as f:
    with open('resources/industries.json', 'r', encoding='utf-8') as f:
        data = json.load(f)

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
                included_past_positions.append([i["id"], i["position"]])

    # print(included_past_positions)

    list_of_similar_positions = []

    # print(included_past_positions)

    if included_past_positions:

        for i in included_past_positions:
            i.append(SequenceMatcher(None, i[1], position).ratio())
            list_of_similar_positions.append(i)

    else:
        pass

    list_of_similar_positions.sort(key=operator.itemgetter(2), reverse=True)

    return list_of_similar_positions


def default_template_resume_test_pdf(resume, position, industry, version):
    version = str(version)
    full_filename = position + "_resume" + version + ".pdf"
    doc = SimpleDocTemplate(full_filename, pagesize=letter,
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

        if resume["first_name"]:
            first_name = resume["first_name"]
        else:
            first_name = ""

        if resume["middle_name"]:
            middle_name = resume["middle_name"]
        else:
            middle_name = ""

        if resume["last_name"]:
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

            order = resume_order_test(position, industry, resume["experience"])

            if order:

                for i in order:

                    for k in resume["experience"]:

                        if k["id"] == i[0]:

                            # Populating story list to later create the resume

                            ptext = '<font size=11><b>{}</b></font>'.format(k["company_name"])
                            Story.append(Paragraph(ptext, styles["Normal"]))

                            start_dmy = datetime.strptime(k["work_start_date"], '%Y-%m-%d')
                            start_date = str(start_dmy.year)
                            end_dmy = datetime.strptime(k["work_end_date"], '%Y-%m-%d')
                            end_date = str(end_dmy.year)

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



                        else:
                            pass

            else:

                for i in resume["experience"]:
                    ptext = '<font size=11><b>{}</b></font>'.format(i["company_name"])
                    Story.append(Paragraph(ptext, styles["Normal"]))

                    start_dmy = datetime.strptime(i["work_start_date"], "%Y-%m-%d")
                    start_date = str(start_dmy.year)
                    end_dmy = datetime.strptime(i["work_end_date"], "%Y-%m-%d")
                    end_date = str(end_dmy.year)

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

            else:
                pass

            Story.append(Spacer(1, 12))
            Story.append(Spacer(1, 12))

        else:
            pass

        # SKILLS

        if resume["skills"]:

            ptext = '<font size=16><b>{}</b></font>'.format("SKILLS")
            Story.append(Paragraph(ptext, styles["Normal"]))

            Story.append(Spacer(1, 12))
            Story.append(Spacer(1, 12))

            ptext = '<font size=11>{}</font>'.format(", ".join(resume["skills"]))
            Story.append(Paragraph(ptext, styles["Normal2"]))

            Story.append(Spacer(1, 12))
            Story.append(Spacer(1, 12))

        else:
            pass

        # TOOLS

        if resume["tools"]:

            ptext = '<font size=16><b>{}</b></font>'.format("TOOLS")
            Story.append(Paragraph(ptext, styles["Normal"]))

            Story.append(Spacer(1, 12))
            Story.append(Spacer(1, 12))

            ptext = '<font size=11>{}</font>'.format(", ".join(resume["tools"]))
            Story.append(Paragraph(ptext, styles["Normal2"]))

            Story.append(Spacer(1, 12))
            Story.append(Spacer(1, 12))

        else:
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

        else:
            pass

        doc.build(Story)

    else:
        print("resume object empty or none")


res = {
    "first_name": "Camille",
    "middle_name": "Reubens",
    "last_name": "Moore",
    "address": "115 Bulleen Rd",
    "city": "Balwyn North",
    "state": "Victoria",
    "country": "Australia",
    "zip_code": 1234,
    "phone": "98899889",
    "email": "careub@tests.com",
    "profile_summary": "Highly creative and multitalented Graphic Designer with extensive experience in multimedia, marketing and print design. Exceptional collaborative and interpersonal skills; dynamic team player with well-developed written and verbal communication abilities. Highly skilled in client and vendor relations and negotiations; talented at building and maintaining “win-win” partnerships. Passionate and inventive creator of innovative marketing strategies and campaigns; accustomed to performing in deadline-driven environments with an emphasis on working within budget requirements.",
    "skills": [
        "Website Design",
        "Video Editing",
        "Video Photomontages",
        "Photograph Restoration",
        "Retouching",
        "Lithography",
        "3D Animation"
    ],
    "tools": [
        "Adobe Creative Suite",
        "Photoshop",
        "InDesign",
        "Illustrator",
        "AutoCAD"
    ],
    "languages": [
        {
            'language': 'ENGLISH',
            'level': 'NATIVE OR BILINGUAL PROFICIENCY'
        },
        {
            'language': 'FRENCH',
            'level': 'NATIVE OR BILINGUAL PROFICIENCY'
        },

    ],
    "experience": [
        {
            "company_name": "Market Studios Ltd.",
            "company_location": "Norwalk, California",
            "position_name": "software developer",
            "currently_working_here": False,
            "work_start_date": "2016-04-02",
            "work_end_date": "2018-04-03",
            "id": 1,
            "industry_name": "information and communication technology",
            "subindustry_name": "Software Engineering",
            "position_description": "Successfully translated subject matter into concrete design for newsletters, promotional materials and sales collateral. Created design theme and graphics for marketing and sales presentations, training videos and corporate websites. Participated in team effort to produce streamlined production of policy manuals and educational materials for newly hired employees and freelance designers.",
            "selected_accomplishment_1": "Earned several awards for providing graphic design support to both headquarter employees and hundreds of field offices.",
            "selected_accomplishment_2": "Coordinated staff participation in community-sponsored charitable events.",
            "selected_accomplishment_3": "Managed accounting and back office management"
        },
        {
            "company_name": "Cygnet Media Productions",
            "company_location": "Surrey Hills, Melbourne",
            "position_name": "3D illustrator",
            "currently_working_here": False,
            "work_start_date": "2012-04-02",
            "work_end_date": "2014-04-02",
            "id": 2,
            "industry_name": "information and communication technology",
            "subindustry_name": "Software Engineering",
            "position_description": "Successfully manage and coordinate graphic design projects from concept through completion. Work closely with clients to create vision, conceive designs, and consistently meet deadlines and requirements. Effectively build, motivate, and direct design and production teams. Coordinate freelance designers, consultants and vendors to meet all project requirements. Create and conduct highly persuasive sales and marketing presentations. Expertly convert features to benefits to achieve client objectives. Manage all operational, strategic, financial, quote/bid, staffing, and administrative functions.",
            "selected_accomplishment_1": "Successfully completed client projects worth up to $470,000",
            "selected_accomplishment_2": "Provided proposal layout and design for million-dollar corporate contracts under extremely tight deadlines",
            "selected_accomplishment_3": "Established trusting relationships with designers, vendors, and key clients"
        }
    ],
    "education": [
        {
            "degree": "Bachelor of Arts in Marketing, Minor in Graphic Arts",
            "institution_name": "University of Melbourne",
            "education_start_date": "2012-06-14",
            "education_end_date": "2013-06-14",
            "id": 1
        },
        {
            "degree": "3D Animation",
            "institution_name": "Swinbourne University",
            "education_start_date": "2015-06-14",
            "education_end_date": "2016-06-14",
            "id": 2
        }
    ],
    "referees": [
        {
            "first_name": "Laura",
            "last_name": "Paroux",
            "id": 1,
            "current_position_name": "Professor of Arts - Melbourne University",
            "phone": "0423 432 895",
            "email": "laura@testmail.com"
        },
        {
            "first_name": "Anne",
            "last_name": "Jones",
            "id": 1,
            "current_position_name": "Professor of Arts - Melbourne University",
            "phone": "0423 432 895",
            "email": "laura@testmail.com"
        }
    ]
}

v = random.randint(1, 100000)
default_template_resume_test_pdf(res, "software developer", "Software Engineering", v)
