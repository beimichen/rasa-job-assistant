import random
import json
import logging, sys
import boto3
import os

s3 = boto3.resource('s3', region_name='us-west-2')
bucket = s3.Bucket('YOUR_S3_BUCKET')
specialist_question = bucket.Object('positions.json')


def check_environment():
    try:
        environment = "https://YOUR_APP_HOST"
        admin = os.environ['admin']
        password = os.environ['password']
        print(environment)
        return environment, admin, password
    except:
        environment = "http://127.0.0.1:8000"
        admin = os.environ.get('DB_ADMIN','admin')
        password = os.environ.get('DB_PASSWORD','CHANGE_ME')
        print(environment)
        return environment, admin, password


def get_position_questions(position, NUMBER_OF_GENERAL_QUESTIONS):

    environment, admin, password = check_environment()

    if environment == "http://127.0.0.1:8000":
        with open('./jobassistant_coverletter/jobassistant_coverletter/job_application/resources/positions.json', 'r',
                  encoding='utf-8') as f:
            data = json.load(f)
            print(data)
            questions = data[position]['body']
    elif environment == "https://YOUR_APP_HOST":
        data = json.loads(specialist_question.get()['Body'].read())
        print(data)
        questions = data[position]['body']

    objects_with_question_for_bot = []

    for i in questions:
        if i["question"]:
            objects_with_question_for_bot.append(i)

    if len(objects_with_question_for_bot) >= NUMBER_OF_GENERAL_QUESTIONS:
        final_selection_questions = random.sample(objects_with_question_for_bot, NUMBER_OF_GENERAL_QUESTIONS)
        num_of_questions = len(final_selection_questions)
    else:
        within_limit_random_num_of_questions = random.randint(2, len(objects_with_question_for_bot))
        final_selection_questions = random.sample(objects_with_question_for_bot, within_limit_random_num_of_questions)
        num_of_questions = len(final_selection_questions)

    return num_of_questions, final_selection_questions
