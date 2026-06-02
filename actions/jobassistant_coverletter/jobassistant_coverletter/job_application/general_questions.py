import random
import json
import logging, sys
import boto3
import os

s3 = boto3.resource('s3', region_name='us-west-2')
bucket = s3.Bucket('YOUR_S3_BUCKET')
general_question = bucket.Object('general_questions.json')


def check_environment():
    try:
        environment = "https://YOUR_APP_HOST"
        admin = os.environ['admin']
        password = os.environ['password']
        return environment, admin, password
    except:
        environment = 'https://YOUR_APP_HOST'
        admin = 'postgres'
        password = os.environ.get('DB_PASSWORD','CHANGE_ME')
        return environment, admin, password


logging.basicConfig(stream=sys.stderr, level=logging.DEBUG)


def format_text(slug, fillers, position, company):
    final_fillers = []

    for i in fillers:
        if i == "position":
            final_fillers.append(position)
        elif i == "company":
            final_fillers.append(company)
        else:
            logging.error("NO MATCH FILLER")

    text_complete = slug.format(*final_fillers)
    return text_complete


def get_general_questions(raw_position, company, NUMBER_OF_GENERAL_QUESTIONS):

    environment, admin, password = check_environment()

    if environment == "http://127.0.0.1:8000":
        with open('./jobassistant_coverletter/jobassistant_coverletter/job_application/resources/general_questions.json', 'r', encoding='utf-8') as f:
            data = json.load(f)
            questions = data["general_questions"]
    elif environment == "https://YOUR_APP_HOST":
        data = json.loads(general_question.get()['Body'].read())
        questions = data["general_questions"]

    # randomly select general questions
    final_selection = random.sample(questions, NUMBER_OF_GENERAL_QUESTIONS)

    questions_and_lead_ins = {}

    counter = 0

    position = raw_position.title()

    for i in final_selection:
        counter += 1
        title = "q" + str(counter)
        questions_and_lead_ins[title] = {}

        question_lead_in_pair = []
        # generate question

        question_extracted = random.sample(i['content'], 1)
        question = question_extracted[0]
        question_slug = question['slug']
        question_fillers = question['fillers']

        question_complete = format_text(question_slug, question_fillers, position, company)
        questions_and_lead_ins[title]['question'] = question_complete
        logging.info("QUESTION:" + question_complete)

        # generate lead_in
        lead_in_extracted = random.sample(i['lead_ins'], 1)
        lead_in = lead_in_extracted[0]
        lead_slug = lead_in["lead_slug"]
        lead_fillers = lead_in["fillers"]

        lead_in_complete = format_text(lead_slug, lead_fillers, position, company)
        questions_and_lead_ins[title]['lead_in'] = lead_in_complete

        logging.info("LEAD_IN:" + lead_in_complete)

        logging.info(questions_and_lead_ins)
    return questions_and_lead_ins
