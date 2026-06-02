from __future__ import absolute_import
from __future__ import division
from __future__ import unicode_literals

from rasa_sdk import Action
from rasa_sdk import ActionExecutionRejection
from rasa_sdk.forms import FormAction, REQUESTED_SLOT
from rasa_sdk.events import SlotSet, UserUttered, FollowupAction, UserUtteranceReverted, ConversationPaused
from rasa_sdk.executor import CollectingDispatcher
from rasa_sdk import Tracker
from typing import Dict, Text, Any, List, Union

from jobassistant_coverletter.jobassistant_coverletter.job_application import cover_letter
from jobassistant_coverletter.jobassistant_coverletter.job_application.general_questions import get_general_questions
from jobassistant_coverletter.jobassistant_coverletter.job_application.lookup_positions import lookup_position
from jobassistant_coverletter.jobassistant_coverletter.job_application.position_questions import get_position_questions
from jobassistant_coverletter.jobassistant_coverletter.job_application.pdf_generation_coverletter import pdf_cover_letter
from jobassistant_coverletter.jobassistant_coverletter.job_application.pdf_generation_resume import default_template_resume_pdf

from find_job_titles import FinderAcora
from gingerit.gingerit import GingerIt
from profanity_check import predict, predict_prob
from JobTitleClassifier import JobTitleClassifier

import os
import json
import requests
from ast import literal_eval
import copy
import re
import boto3
import random


finder = FinderAcora()

parser = GingerIt()

s3 = boto3.resource('s3', region_name='us-west-2')
bucket = s3.Bucket('YOUR_S3_BUCKET')
positions_object = bucket.Object('positions.json')


def check_environment():
    try:
        environment = "https://staging.jobassistant.com"
        admin = os.environ['admin']
        password = os.environ['password']
        print(environment)
        return environment, admin, password
    except:
        environment = "http://127.0.0.1:8000"
        admin = os.environ.get('DB_ADMIN', 'admin')
        password = os.environ.get('DB_PASSWORD', 'CHANGE_ME')
        print(environment)
        return environment, admin, password


class AskJobAd(Action):
    def name(self):
        return 'action_ask_job_ad'

    def run(self, dispatcher: CollectingDispatcher, tracker: Tracker, domain: Dict[Text, Any]) -> List[Dict[Text, Any]]:

        dispatcher.utter_message("Hi! I'm JobAssistant, your friendly AI assistant. I'm here to help land you a job! To begin, please copy and paste the entire job ad of the position you're going for. If you don't have a full job ad, just type the title of the position.")

        return []


class AskPosition(Action):
    def name(self):
        return 'action_ask_position'

    def run(self, dispatcher: CollectingDispatcher, tracker: Tracker, domain: Dict[Text, Any]) -> List[Dict[Text, Any]]:

        dispatcher.utter_template('utter_ask_job', tracker)

        return []


class StorePositionAnswer(Action):
    def name(self):
        return 'action_store_position_answer'

    def run(self, dispatcher: CollectingDispatcher, tracker: Tracker, domain: Dict[Text, Any]) -> List[Dict[Text, Any]]:

        text = tracker.current_state()['latest_message']['text']

        text_copy = copy.copy(text)

        shortened_text = text_copy[:180]
        shortened_text = shortened_text.title()
        print("SHORTENED_TEXT:")
        print(shortened_text)

        environment, admin, password = check_environment()

        payload = { 'username': admin, 'password': password}
        # payload = {'username': 'postgres', 'password': os.environ.get('DB_PASSWORD', 'CHANGE_ME')}
        # payload = {'username': os.environ.get('DB_ADMIN', 'admin'), 'password': os.environ.get('DB_PASSWORD', 'CHANGE_ME')}
        token_url = environment + "/cover-letter-api/api-token-auth/"
        raw_job_title_url = environment + "/cover-letter-api/raw_job_title/"

        r = requests.post(token_url, data=payload)
        token = r.text
        token = literal_eval(token)
        token = token["token"]
        headers = {'Authorization': 'Token ' + token}

        try:
            job = finder.findall(shortened_text)
            if job:
                job = job[0].match
                job_title = job.lower()
                # self.raw_position = job_title
                print("RAW_POSITION: " + job_title)
                reconciled_position = lookup_position(job_title)
                print(reconciled_position)
                if reconciled_position:
                    # self.reconciled_position = reconciled_position
                    print("Reconciled position success")
                    return [
                        SlotSet('job', job),
                        SlotSet('reconciled_job', reconciled_position),
                        SlotSet('raw_job_title', job),
                        FollowupAction('action_ask_company_name')
                    ]
                else:
                    strings = sorted(
                        [x.split('\t') for x in
                         open('JobTitleClassifier/recon - classifier labels', 'r').read().split('\n') if
                         len(x)])
                    vectors = JobTitleClassifier.load_string_associated_vectors(
                        'JobTitleClassifier/recon - stage one vectors')
                    jt = JobTitleClassifier.JobTitleClassifier(strings, vectors)
                    print("classifying job")
                    classifications = jt.classify(job)
                    job_titles = [classification[1] for classification in classifications]
                    job_confidences = [classification[0] for classification in classifications]
                    valid_job = ""
                    for index, value in enumerate(job_confidences):
                        if value >= 0.9:
                            valid_job = job_titles[index]
                    if valid_job:
                        print("Valid Job Title! " + valid_job)
                        return [
                            SlotSet('job', job),
                            SlotSet('reconciled_job', valid_job),
                            SlotSet('raw_job_title', job),
                            FollowupAction('action_ask_company_name')
                        ]
                    else:
                        job = shortened_text
                        data = {"job_title": job}
                        requests.post(raw_job_title_url, headers=headers, data=data)
                        dispatcher.utter_template('utter_currently_dont_support', tracker)
                        return []
            else:
                dispatcher.utter_template('utter_wrong_jobtitle', tracker)
                return [UserUtteranceReverted()]
        except:
            print('error handling job position')


class AskCompanyName(FormAction):
    def name(self):
        return 'action_ask_company_name'

    def run(self, dispatcher: CollectingDispatcher, tracker: Tracker, domain: Dict[Text, Any]) -> List[Dict[Text, Any]]:
        dispatcher.utter_template('utter_ask_org', tracker)

        return []


class StoreCompanyName(FormAction):
    def name(self):
        return 'action_store_company_name'

    def run(self, dispatcher: CollectingDispatcher, tracker: Tracker, domain: Dict[Text, Any]) -> List[Dict[Text, Any]]:
        text = tracker.current_state()['latest_message']['text']
#         # text = text.replace('/', '')
        query = text
        stopwords = ['ltd', 'pty', '.ltd', '.pty', 'Co', 'inc', 'corp', '.co', '.inc', '.corp']
        querywords = query.split()

        resultwords = [word for word in querywords if word.lower() not in stopwords]
        result = ' '.join(resultwords)

        print(text)

        if len(result.split()) > 5:
            dispatcher.utter_template('utter_ask_company_name_only', tracker)
            return [UserUtteranceReverted()]
        else:
            return[
                SlotSet('org', text),
                FollowupAction('action_ask_contact_name')
            ]


class AskContactName(FormAction):
    def name(self):
        return 'action_ask_contact_name'

    def run(self, dispatcher: CollectingDispatcher, tracker: Tracker, domain: Dict[Text, Any]) -> List[Dict[Text, Any]]:
        dispatcher.utter_template('utter_ask_person', tracker)

        return []


class StoreContactName(FormAction):
    def name(self):
        return 'action_store_contact_name'

    def run(self, dispatcher: CollectingDispatcher, tracker: Tracker, domain: Dict[Text, Any]) -> List[Dict[Text, Any]]:
        text = tracker.current_state()['latest_message']['text']
        # text = text.replace('/','')
        print(text)
        if len(text.split()) > 3:
            dispatcher.utter_template('utter_ask_contact_name_only', tracker)
            return [UserUtteranceReverted()]
        else:
            return[
                SlotSet('person', text),
                # FollowupAction('action_verify_correct')
            ]


class VerifyCorrect(FormAction):
    def name(self):
        return 'action_verify_correct'

    def run(self, dispatcher: CollectingDispatcher, tracker: Tracker, domain: Dict[Text, Any]) -> List[Dict[Text, Any]]:
        text = tracker.current_state()['latest_message']['text']
        # text = text.replace('/', '')
        print(text)

        buttons = [
            {'title': 'correct', 'payload': '/inform_correct'},
            {'title': 'incorrect', 'payload': '/inform_incorrect'},
        ]

        job_title = tracker.get_slot('job')

        # if isinstance(job_title, (list,)):
        #     job_title = job_title[0]

        company = tracker.get_slot('org')
        company = company.title()

        # if isinstance(company, (list,)):
        #     company = company[0]

        person = tracker.get_slot('person')
        person = person.title()

        # if isinstance(person, (list,)):
        #     person = person[0]

        if person.lower() == 'skip':
            dispatcher.utter_button_message(
                f"You want to work for {company} as a {job_title}.", buttons)
        else:
            dispatcher.utter_button_message(
                f"You want to work for {company} as a {job_title} and the contact's name is {person}.", buttons)

        return [
            SlotSet('person', person),
        ]


class CheckJobAd(FormAction):

    def name(self):
        return 'action_check_job_ad'

    def run(self, dispatcher: CollectingDispatcher, tracker: Tracker, domain: Dict[Text, Any]) -> List[Dict[Text, Any]]:
        environment, admin, password = check_environment()
        print("DEBUG ENV:")
        print(environment)
        text = tracker.current_state()['latest_message']['text']
        payload = {'username': admin, 'password': password}
        token_url = environment + "/cover-letter-api/api-token-auth/"
        raw_job_title_url = environment + "/cover-letter-api/raw_job_title/"

        r = requests.post(token_url, data=payload)
        token = r.text
        token = literal_eval(token)
        token = token["token"]
        headers = {'Authorization': 'Token ' + token}

        if len(text) > 180:
            text_shortened = text[:180]
            try:
                def detect_camel_case(s):
                    s_list = s.split()
                    bool_list = []
                    for s in s_list:
                        bool_list.append(bool(re.search('(?:[A-Z])(?:\S?)+(?:[A-Z])(?:[a-z])+', s)))
                    if any(bool_list):
                        return True
                    else:
                        return False
                partitioned_text = text_shortened.partition('___')
                raw_job = partitioned_text[0]
                print('RAW JOB: ' + raw_job)
                raw_job = re.sub('_hyphen_', ' ', raw_job)
                print('RAW WITHOUT HYPHEN: ' + raw_job)
                raw_job = raw_job.title()
                print("TITLED JOB: " + raw_job)
                # possible_company = ""
                raw_job_lower_case = raw_job.lower()

                possible_company = partitioned_text[2].partition('___')
                possible_company = possible_company[0]
                print("RAW COMPANY: " + possible_company)
                if ' at ' in raw_job_lower_case:
                    possible_company = raw_job_lower_case.partition(' at ')
                    print(possible_company)
                    possible_company = possible_company[2]
                    print(possible_company)
                    company = possible_company
                    print("PARSED COMPANY:  " + company)
                else:
                    print('inside else statement for possible company')

                    if 'reviews' in possible_company:
                        possible_company = ''.join([i for i in possible_company if not i.isdigit()])
                        possible_company = re.sub('reviews', '', possible_company)
                        print("COMPANY WITH REVIEW: " + possible_company)
                        if "," in possible_company:
                            possible_company = possible_company.partition(',')
                            possible_company = possible_company[0]
                            company = possible_company
                        elif "_hyphen_" in possible_company:
                            possible_company = possible_company.partition('_hyphen_')
                            possible_company = possible_company[0]
                            company = possible_company
                    else:
                        if '_hyphen_' in possible_company:
                            possible_company = possible_company.partition('_hyphen_')
                            possible_company = possible_company[0]
                            company = possible_company
                            print("COMPANY WITHOUT HYPHEN: " + company)
                        if len(possible_company.split()) >= 4:
                            if '_hyphen_' not in possible_company:
                                if detect_camel_case(possible_company):
                                    print('Most likely from linkedin')
                                    possible_company_1 = possible_company
                                    possible_company_2 = re.sub(r"([A-Z])", r" \1", possible_company).split()
                                    possible_company_2 = " ".join(possible_company_2)
                                    changes = [i for i in range(len(possible_company_1 )) if possible_company_1 [i] != \
                                               possible_company_2[i]]
                                    company = possible_company[0:changes[0]]
                                else:
                                    company = ""
                            else:
                                print('Most likely from Adzuna 1')
                                company = ""
                        elif ':' in possible_company or '$' in possible_company:
                            print('Most likely from Adzuna 2')
                            print(possible_company)
                            if '___Company:___' in text:
                                print('Inside ___company___ block')
                                company_string = text.partition('___Company:___')
                                company_string = company_string[2].partition("___")
                                company_string = company_string[0]
                                company = company_string
                            else:
                                company = ""
                        else:
                            check_beginning_of_company = possible_company[:3]
                            int_flag = False
                            if any(i.isdigit() for i in check_beginning_of_company):
                                int_flag = True

                            if int_flag == True:
                                company = ''.join([i for i in possible_company if not i.isdigit()])
                                company = company.partition()
                                company = re.sub(u'u\002E', '', company)
                            else:
                                company = possible_company

            except Exception as e:
                print('in except block for company and job')
                print(e)
                raw_job = ""
                company = ""

            job = raw_job.title()
            print('JOB: ' + raw_job)
            print('COMPANY: ' + company)
            job = finder.findall(job)
            # print("Finder result:" + job[0].match)

            try:
                print('inside action job ad')
                if job:
                    job = job[0].match
                    job_title = job.lower()
                    reconciled_position = lookup_position(job_title)
                    if reconciled_position and company != "":
                        return [
                            SlotSet('job', job),
                            SlotSet('reconciled_job', reconciled_position),
                            SlotSet('org', company),
                            SlotSet('job_ad', text),
                            SlotSet('raw_job_title', raw_job),
                            FollowupAction('action_ask_contact_name')
                        ]
                    elif reconciled_position and company == "":
                        return [
                            SlotSet('job', job),
                            SlotSet('reconciled_job', reconciled_position),
                            SlotSet('job_ad', text),
                            SlotSet('raw_job_title', raw_job),
                            FollowupAction('action_ask_company_name')
                        ]
                    else:
                        strings = sorted(
                            [x.split('\t') for x in
                             open('JobTitleClassifier/recon - classifier labels', 'r').read().split('\n') if
                             len(x)])
                        vectors = JobTitleClassifier.load_string_associated_vectors(
                            'JobTitleClassifier/recon - stage one vectors')
                        jt = JobTitleClassifier.JobTitleClassifier(strings, vectors)
                        print("classifying job")
                        job_lower = job.lower()
                        classifications = jt.classify(job_lower)
                        job_titles = [classification[1] for classification in classifications]
                        job_confidences = [classification[0] for classification in classifications]
                        valid_job = ""
                        for index, value in enumerate(job_confidences):
                            if value >= 0.9:
                                valid_job = job_titles[index]
                        if valid_job and company != "":
                            # self.reconciled_position = valid_job
                            print("Valid Job Title! " + valid_job)
                            return [
                                SlotSet('job', job),
                                SlotSet('reconciled_job', valid_job),
                                SlotSet('org', company),
                                SlotSet('job_ad', text),
                                SlotSet('raw_job_title', raw_job),
                                FollowupAction('action_ask_contact_name')
                            ]
                        elif valid_job and company == "":
                            return [
                                SlotSet('job', job),
                                SlotSet('reconciled_job', valid_job),
                                SlotSet('job_ad', text),
                                SlotSet('raw_job_title', raw_job),
                                FollowupAction('action_ask_company_name')
                            ]
                        else:
                            data = {"job_title": raw_job}
                            requests.post(raw_job_title_url, headers=headers, data=data)
                            dispatcher.utter_template('utter_currently_dont_support', tracker)
                            return []
                else:
                    job = text[:180].title()
                    print('JOB: ' + raw_job)
                    print('COMPANY: ' + company)
                    job = finder.findall(job)
                    if job:
                        job = job[0].match
                        job_title = job.lower()
                        reconciled_position = lookup_position(job_title)
                        if reconciled_position:
                            return [
                                SlotSet('job', job),
                                SlotSet('reconciled_job', reconciled_position),
                                SlotSet('job_ad', text),
                                SlotSet('raw_job_title', raw_job),
                                FollowupAction('action_ask_company_name')
                            ]
                        else:
                            data = {"job_title": raw_job}
                            requests.post(raw_job_title_url, headers=headers, data=data)
                            dispatcher.utter_template('utter_currently_dont_support', tracker)
                            return []
                    else:
                        dispatcher.utter_message('Could not find the job title in the ad. Please make sure you copy and pasted \
                                        the ad with titles and job description. Try typing only the job title so I can help you.')
                        return [
                            UserUtteranceReverted(),
                        ]
            except:
                job = text[:180].title()
                print('JOB: ' + raw_job)
                print('COMPANY: ' + company)
                job = finder.findall(job)
                if job:
                    job = job[0].match
                    job_title = job.lower()
                    reconciled_position = lookup_position(job_title)
                    if reconciled_position:
                        return [
                            SlotSet('job', job),
                            SlotSet('reconciled_job', reconciled_position),
                            SlotSet('job_ad', text),
                            SlotSet('raw_job_title', raw_job),
                            FollowupAction('action_ask_company_name')
                        ]
                    else:
                        data = {"job_title": raw_job}
                        requests.post(raw_job_title_url, headers=headers, data=data)
                        dispatcher.utter_template('utter_currently_dont_support', tracker)
                        return []
                else:
                    dispatcher.utter_message('Could not find the job title in the ad. Please make sure you copy and pasted \
                                                        the ad with titles and job description. Try typing only the job title so I can help you.')
                    return [
                        UserUtteranceReverted(),
                    ]
        else:
            try:
                text_shortened = text[:180]
                text_shortened = text_shortened.title()
                job = finder.findall(text_shortened)

                if job:
                    job = job[0].match
                    job_title = job.lower()
                    # self.raw_position = job_title
                    print("RAW_POSITION: " + job_title)
                    reconciled_position = lookup_position(job_title)
                    print(reconciled_position)
                    if reconciled_position:
                        # self.reconciled_position = reconciled_position
                        print("Reconciled position success")
                        return [
                            SlotSet('job', job),
                            SlotSet('reconciled_job', reconciled_position),
                            SlotSet('raw_job_title', job),
                            FollowupAction('action_ask_company_name')
                        ]
                    else:
                        print('DEBUG JOB')
                        print(job)
                        strings = sorted(
                            [x.split('\t') for x in
                             open('JobTitleClassifier/recon - classifier labels', 'r').read().split('\n') if
                             len(x)])
                        vectors = JobTitleClassifier.load_string_associated_vectors(
                            'JobTitleClassifier/recon - stage one vectors')
                        jt = JobTitleClassifier.JobTitleClassifier(strings, vectors)
                        print("classifying job")
                        job_lower = job.lower()
                        classifications = jt.classify(job_lower)
                        print(classifications)
                        job_titles = [classification[1] for classification in classifications]
                        job_confidences = [classification[0] for classification in classifications]
                        valid_job = ""
                        for index, value in enumerate(job_confidences):
                            if value >= 0.9:
                                valid_job = job_titles[index]
                        print(valid_job)
                        if valid_job:
                            print("Valid Job Title! " + valid_job)
                            return [
                                SlotSet('job', job),
                                SlotSet('reconciled_job', valid_job),
                                SlotSet('raw_job_title', job),
                                FollowupAction('action_ask_company_name')
                            ]
                        else:
                            job = text_shortened
                            data = {"job_title": job}
                            requests.post(raw_job_title_url, headers=headers, data=data)
                            dispatcher.utter_template('utter_currently_dont_support', tracker)
                            return []
                else:
                    dispatcher.utter_template('utter_wrong_jobtitle', tracker)
                    return [UserUtteranceReverted()]
            except:
                print('error handling job position')


class CoverLetterForm(FormAction):

    def __init__(self):
        self.raw_position = ""
        # self.job_ad = ""
        self.reconciled_position = ""
        self.company = ""

    def name(self):
        return "cover_letter_form"

    @staticmethod
    def required_slots(tracker: Tracker) -> List[Text]:
        return ["job", "org", "person"]  # ["job", "org", "person"]

    def slot_mappings(self):
        # type: () -> Dict[Text: Union[Dict, List[Dict]]]
        """A dictionary to map required slots to
            - an extracted entity
            - intent: value pairs
            - a whole message
            or a list of them, where a first match will be picked"""

        return {
            "job": [self.from_text()],
            "org": [self.from_text()],
            # not_intent="inform_person")],
            "person": [self.from_text()],
            # not_intent="inform_org")],
        }  # TODO: separate person as it's mixing with company

    def validate(self,
                 dispatcher: CollectingDispatcher,
                 tracker: Tracker,
                 domain: Dict[Text, Any]) -> List[Dict]:

        """Validate extracted requested slot
            else reject the execution of the form action
        """
        # extract other slots that were not requested
        # but set by corresponding entity
        slot_values = self.extract_other_slots(dispatcher, tracker, domain)

        # extract requested slot
        slot_to_fill = tracker.get_slot(REQUESTED_SLOT)

        if slot_to_fill:
            slot_values.update(self.extract_requested_slot(dispatcher,
                                                           tracker, domain))
            if not slot_values:
                # reject form action execution
                # if some slot was requested but nothing was extracted
                # it will allow other policies to predict another action
                raise ActionExecutionRejection(self.name(),
                                               "Failed to validate slot {0} "
                                               "with action {1}"
                                               "".format(slot_to_fill,
                                                         self.name()))

        # we'll check when validation failed in order
        # to add appropriate utterances
        for slot, value in slot_values.items():
            if slot == 'job':
                text = tracker.current_state()['latest_message']['text']
                text_copy = copy.copy(text)
                # if len(text) >= 180:
                #     self.job_ad = text
                #     print(self.job_ad)
                text_formatted_for_job_finder= text.title()

                environment, admin, password = check_environment()

                payload = {'username': admin, 'password': password}
                # payload = {'username': 'postgres', 'password': os.environ.get('DB_PASSWORD', 'CHANGE_ME')}
                # payload = {'username': os.environ.get('DB_ADMIN', 'admin'), 'password': os.environ.get('DB_PASSWORD', 'CHANGE_ME')}
                token_url = environment + "/cover-letter-api/api-token-auth/"
                raw_job_title_url = environment + "/cover-letter-api/raw_job_title/"

                r = requests.post(token_url, data=payload)
                token = r.text
                token = literal_eval(token)
                token = token["token"]
                headers = {'Authorization': 'Token ' + token}

                try:
                    job = finder.findall(text_formatted_for_job_finder)
                    if job:
                        job = job[0].match
                        job_title = job.lower()
                        self.raw_position = job_title
                        reconciled_position = lookup_position(job_title)
                        print(reconciled_position)
                        if reconciled_position:
                            self.reconciled_position = reconciled_position
                            print("Reconciled position success")
                            slot_values[slot] = job
                        else:
                            strings = sorted(
                                [x.split('\t') for x in open('JobTitleClassifier/recon - classifier labels', 'r').read().split('\n') if
                                 len(x)])
                            vectors = JobTitleClassifier.load_string_associated_vectors('JobTitleClassifier/recon - stage one vectors')
                            jt = JobTitleClassifier.JobTitleClassifier(strings, vectors)
                            print("classifying job")
                            classifications = jt.classify(job)
                            job_titles = [classification[1] for classification in classifications]
                            job_confidences = [classification[0] for classification in classifications]
                            valid_job = ""
                            for index, value in enumerate(job_confidences):
                                if value >= 0.9:
                                    valid_job = job_titles[index]
                            if valid_job:
                                self.reconciled_position = valid_job
                                print("Valid Job Title! " + valid_job)
                                slot_values[slot] = valid_job
                            else:
                                data = {"job_title": text}
                                job = text
                                requests.post(raw_job_title_url, headers=headers, data=data)
                                dispatcher.utter_template('utter_currently_dont_support', tracker)
                                return self._deactivate()
                    else:
                        dispatcher.utter_template('utter_wrong_jobtitle', tracker)
                        slot_values[slot] = None
                except:
                    print('error handling job position')

            elif slot == 'org':
                text = tracker.current_state()['latest_message']['text']
                query = text
                stopwords = ['ltd', 'pty', '.ltd', '.pty', 'Co', 'inc', 'corp', '.co', '.inc', '.corp']
                querywords = query.split()

                resultwords = [word for word in querywords if word.lower() not in stopwords]
                result = ' '.join(resultwords)

                if len(result.split()) > 5:
                    dispatcher.utter_template('utter_ask_company_name_only', tracker)
                print(text)
                pass
            elif slot == 'person':
                text = tracker.current_state()['latest_message']['text']
                if len(text.split()) > 3:
                    dispatcher.utter_template('utter_ask_contact_name_only', tracker)
                    slot_values[slot] = None
                pass
        # validation succeed, set the slots values to the extracted values
        return [
            SlotSet(slot, value) for slot, value in slot_values.items()
        ]

    def submit(self, dispatcher: CollectingDispatcher,
               tracker: Tracker,
               domain: Dict[Text, Any]) -> List[Dict]:

        text = tracker.current_state()['latest_message']['text']

        print(text)

        buttons = [
            {'title': 'correct', 'payload': '/inform_correct'},
            {'title': 'incorrect', 'payload': '/inform_incorrect'},
        ]

        job_title = tracker.get_slot('job')

        company = tracker.get_slot('org')
        company = company.title()

        person = tracker.get_slot('person')
        person = person.title()

        # if isinstance(person, (list,)):
        #     person = person[0]

        raw_position_from_slot = tracker.get_slot('raw_job_title')

        if raw_position_from_slot:
            raw_position = raw_position_from_slot
        else:
            raw_position = self.raw_position

        reconciled_position_from_slot = tracker.get_slot('reconciled_job')

        if reconciled_position_from_slot:
            reconciled_position = reconciled_position_from_slot
        else:
            reconciled_position = self.reconciled_position.lower()

        dispatcher.utter_button_message(
            f"You want to work for {company} as a {raw_position} and the contact's name is {person}", buttons)

        return [
            SlotSet('job', job_title),
            SlotSet('reconciled_job', reconciled_position),
            SlotSet('org', company),
            SlotSet('person', person),
            SlotSet('raw_job_title', raw_position),
        ]


class ResetFormSlotsAndAskPositionAgain(Action):

    def name(self):
        return "action_reset_form_slots_and_ask_position_again"

    def run(self, dispatcher: CollectingDispatcher, tracker: Tracker, domain: Dict[Text, Any]) -> List[Dict[Text, Any]]:
        text = tracker.current_state()['latest_message']['text']

        dispatcher.utter_message("Please type only the job position.")

        return [
            SlotSet('job', None),
            SlotSet('org', None),
            SlotSet('person', None),
        ]


class AskCompanyAgain(Action):
    def name(self):
        return "action_ask_company_again"

    def run(self, dispatcher: CollectingDispatcher, tracker: Tracker, domain: Dict[Text, Any]) -> List[Dict[Text, Any]]:
        text = tracker.current_state()['latest_message']['text']
        # text = text.replace('/', '')

        environment, admin, password = check_environment()

        payload = {'username': admin, 'password': password}
        # payload = {'username': 'postgres', 'password': os.environ.get('DB_PASSWORD', 'CHANGE_ME')}
        # payload = {'username': os.environ.get('DB_ADMIN', 'admin'), 'password': os.environ.get('DB_PASSWORD', 'CHANGE_ME')}
        token_url = environment + "/cover-letter-api/api-token-auth/"

        r = requests.post(token_url, data=payload)
        token = r.text
        token = literal_eval(token)
        token = token["token"]
        print(token)
        headers = {'Authorization': 'Token ' + token}

        raw_job_title_url = environment + "/cover-letter-api/raw_job_title/"

        try:
            if len(text) > 180 or len(text.split()) > 5:
                print('flag for too long an answer for job title')
                dispatcher.utter_message(
                    'Please type only the job title. It seems you have put more than just the job title.')
                return [SlotSet('job', None),
                        UserUtteranceReverted()]
            else:
                text_formatted = text.title()
                job = finder.findall(text_formatted)
                print(job)
                if job:
                    print('success reconciling job')
                    job = job[0].match
                    job_title = job.lower()
                    reconciled_position = lookup_position(job_title)
                    if reconciled_position:
                        dispatcher.utter_message('Please type the company name only.')
                        return [SlotSet('job', text)]
                    else:
                        dispatcher.utter_template('utter_currently_dont_support', tracker)
                        return [SlotSet('job', None),
                                UserUtteranceReverted()]
                else:
                    print('flag for wrong job title')
                    data = {"job_title": text}
                    requests.post(raw_job_title_url, headers=headers, data=data)
                    dispatcher.utter_template('utter_wrong_jobtitle', tracker)
                    return [UserUtteranceReverted()]
        except:
            print('error handling job position')
            return [UserUtteranceReverted()]


class AskContactNameAgain(Action):
    def name(self):
        return "action_ask_contact_name_again"

    def run(self, dispatcher: CollectingDispatcher, tracker: Tracker, domain: Dict[Text, Any]) -> List[Dict[Text, Any]]:
        text = tracker.current_state()['latest_message']['text']
        # text = text.replace('/', '')

        environment, admin, password = check_environment()

        payload = {'username': admin, 'password': password}
        # payload = {'username': 'postgres', 'password': os.environ.get('DB_PASSWORD', 'CHANGE_ME')}
        # payload = {'username': os.environ.get('DB_ADMIN', 'admin'), 'password': os.environ.get('DB_PASSWORD', 'CHANGE_ME')}
        token_url = environment + "/cover-letter-api/api-token-auth/"

        r = requests.post(token_url, data=payload)
        token = r.text
        token = literal_eval(token)
        token = token["token"]
        print(token)
        headers = {'Authorization': 'Token ' + token}

        raw_company_title_url = environment + "/cover-letter-api/raw_company"

        data = {"company": text}
        requests.post(raw_company_title_url, headers=headers, data=data)

        dispatcher.utter_message("Please type only the contact's name. Please type 'skip' if you don't know who the letter is address to.")

        return [SlotSet('org', text)]


# class SetPersonSlot(Action):
#
#     def name(self):
#         return "action_set_person_slot"
#
#     def run(self, dispatcher: CollectingDispatcher, tracker: Tracker, domain: Dict[Text, Any]) -> List[Dict[Text, Any]]:
#         text = tracker.current_state()['latest_message']['text']
#
#         return [SlotSet('person', text)]


class ShowBasicCoverLetter(Action):
    def name(self):
        return "action_show_basic_cover_letter"

    def run(self, dispatcher: CollectingDispatcher, tracker: Tracker, domain: Dict[Text, Any]) -> List[Dict[Text, Any]]:
        text = tracker.current_state()['latest_message']['text']
        # text = text.replace('/', '')

        print(text)

        user_id = (tracker.current_state())["sender_id"]
        user_id_len = len(user_id)
        user_auth = user_id[36:user_id_len]

        environment, admin, password = check_environment()

        payload = {'username': admin, 'password': password}
        # payload = {'username': 'postgres', 'password': os.environ.get('DB_PASSWORD', 'CHANGE_ME')}
        # payload = {'username': os.environ.get('DB_ADMIN', 'admin'), 'password': os.environ.get('DB_PASSWORD', 'CHANGE_ME')}
        token_url = environment + "/cover-letter-api/api-token-auth/"

        r = requests.post(token_url, data=payload)
        token = r.text
        token = literal_eval(token)
        token = token["token"]

        # headers = {'Authorization': 'Token ' + token}
        # job_ad = tracker.current_state()['events'][1]['text']

        headers = {'Authorization': 'Token ' + token}
        job_ad = tracker.current_state()['events'][7]

        headers = {'Authorization': 'Token ' + token}

        job_title = tracker.get_slot('job')
        reconciled_position = tracker.get_slot('reconciled_job')
        if reconciled_position:
            reconciled_position = reconciled_position.lower()
        raw_job_title = tracker.get_slot('raw_job_title')
        # job_title_lower = job_title.lower()
        # job_title_formatted = job_title_lower.replace(' ', "-")

        raw_position = raw_job_title
        position_title = job_title

        company = tracker.get_slot('org')
        # company = company.lower()
        # company = company.replace(' ', "-")

        person = tracker.get_slot('person')
        print('DEBUG PERSON SLOT:')
        print(person)
        # person = person.lower()
        # person = person.replace(' ', "-")

        # if person:
        #     person = person
        # else:
        #     dispatcher.utter_template('utter_ask_contact_name_only', tracker)

        # if environment == "http://127.0.0.1:8000":
        #
        #     with open('./jobassistant_coverletter/jobassistant_coverletter/job_application/resources/positions.json', 'r',
        #               encoding='utf-8') as f:
        #         position_data = json.load(f)
        # elif environment == "https://staging.jobassistant.com":
        #     position_data = json.loads(positions_object.get()['Body'].read())


        # industry = position_data[reconciled_position]['parent_industry']

        answers_to_general_questions = {}
        answers_to_custom_body_templates = {}

        if user_auth == "None":
            user_auth = False
            resume_data = {}
        else:
            resume_personal_url = environment + "/resume/personal-api/" + user_auth + "/"
            resume_experience_url = environment + "/resume/experience-api/" + user_auth + "/"
            resume_education_url = environment + "/resume/education-api/" + user_auth + "/"
            resume_reference_url = environment + "/resume/reference-api/" + user_auth + "/"

            personal_resume_data = requests.get(resume_personal_url, headers=headers)
            experience_resume_data = requests.get(resume_experience_url, headers=headers)
            education_resume_data = requests.get(resume_education_url, headers=headers)
            reference_resume_data = requests.get(resume_reference_url, headers=headers)

            user_auth = True

            if personal_resume_data.ok:

                personal_resume_data = json.loads(personal_resume_data.text)
                experience_resume_data = json.loads(experience_resume_data.text)
                education_resume_data = json.loads(education_resume_data.text)
                reference_resume_data = json.loads(reference_resume_data.text)

                experience_resume_data_list = []
                education_resume_data_list = []
                reference_resume_data_list = []

                if experience_resume_data != []:
                    print(experience_resume_data)
                    for experience in experience_resume_data:
                        experience_resume_data_list.append(experience)
                if education_resume_data != []:
                    for education in education_resume_data:
                        education_resume_data_list.append(education)
                if reference_resume_data != []:
                    for reference in reference_resume_data:
                        reference_resume_data_list.append(reference)
                if experience_resume_data == [] or education_resume_data == [] or reference_resume_data == []:
                    resume_data = {}
                else:
                    resume_data = personal_resume_data
                    resume_data['experience'] = experience_resume_data_list
                    resume_data['education'] = education_resume_data_list
                    resume_data['referees'] = reference_resume_data_list
                    print(resume_data)
            else:
                resume_data = {}

        position_industry = cover_letter.get_job_industry(reconciled_position)
        position_sub_industry = cover_letter.get_job_sub_industry(reconciled_position)

        buttons = [
            {'title': 'yes, let me personalize it', 'payload': 'yes'},
            {'title': 'no, thank you', 'payload': 'no'},
        ]

        print("DEBUG 5.7 1")
        print("Values passed in for basic coverletter:")
        print("===================================")
        print("company: ",company)
        print("position_title:", reconciled_position)
        print("raw_position", raw_position)
        print("position_ad", job_ad)
        print("contact", person)
        print("position_industry", position_industry)
        print("position_sub_industry", position_sub_industry)
        print("user_id_diagnostics", user_id)
        print("resume", resume_data)
        print("answers_to_general_questions", answers_to_general_questions)
        print("answers_to_custom_body_templates", answers_to_custom_body_templates)
        print("===================================")


        template, pdf_template_components, diagnostic_report_output_basic = cover_letter.write_cover_letter(
            company_raw=company,  # Entity extracted from chat passed from Rasa
            position_title=reconciled_position,  # Entity extracted from chat passed from Rasa
            raw_position=raw_position,
            position_ad=job_ad,  # Entity extracted from chat passed from Rasa
            contact=person,  # Entity extracted from chat passed from Rasa
            position_industry=position_industry,
            # Done through API in Rasa Custom Actions after reconciling position- related industry
            position_sub_industry=position_sub_industry,
            # Done through API in Rasa Custom Actions after reconciling position- related sub ind
            user_id_diagnostics=user_id,
            resume=resume_data,  # Done through API in Rasa Custom Actions
            answers_to_general_questions=answers_to_general_questions,
            # For personalizing resume cover letter later, emtpy dic initiallya
            answers_to_custom_body_templates=answers_to_custom_body_templates
            # For personalizing resume cover letter later, emtpy dic initially
        )

        template_json = json.dumps(template)

        data = {
            "sender": user_id,
            "data": template_json
        }

        # post_template_url = "http://staging.jobassistant.com/cover-letter-api/create-basic-cover-letter/"
        # requests.post(post_template_url, headers=headers, data=data)

        dispatcher.utter_button_message(
            "Here's your cover letter so far: " + '"' + template + '."' + "\n Would you like to personalise this cover letter?",
            buttons
        )

        return [
            SlotSet('user_auth', user_auth),
            SlotSet('sender_id', user_id),
        ]


class ShowBasicCoverLetterAfterInformIncorrect(Action):
    def name(self):
        return "action_show_basic_cover_letter_after_inform_incorrect"

    def run(self, dispatcher: CollectingDispatcher, tracker: Tracker, domain: Dict[Text, Any]) -> List[Dict[Text, Any]]:
        text = tracker.current_state()['latest_message']['text']
        # text = text.replace('/', '')

        print(text)

        user_id = (tracker.current_state())["sender_id"]
        user_id_len = len(user_id)
        user_auth = user_id[36:user_id_len]

        environment, admin, password = check_environment()

        payload = {'username': admin, 'password': password}
        # payload = {'username': 'postgres', 'password': os.environ.get('DB_PASSWORD', 'CHANGE_ME')}
        # payload = {'username': os.environ.get('DB_ADMIN', 'admin'), 'password': os.environ.get('DB_PASSWORD', 'CHANGE_ME')}
        token_url = environment + "/cover-letter-api/api-token-auth/"

        r = requests.post(token_url, data=payload)
        token = r.text
        token = literal_eval(token)
        token = token["token"]

        # headers = {'Authorization': 'Token ' + token}
        # job_ad = tracker.current_state()['events'][1]['text']

        headers = {'Authorization': 'Token ' + token}
        job_ad = tracker.current_state()['events'][7]

        headers = {'Authorization': 'Token ' + token}

        job_title = tracker.get_slot('job')
        reconciled_position = tracker.get_slot('reconciled_job')
        reconciled_position = reconciled_position.lower()
        raw_job_title = tracker.get_slot('raw_job_title')
        job_title_lower = job_title.lower()
        # job_title_formatted = job_title_lower.replace(' ', "-")

        raw_position = raw_job_title
        position_title = job_title

        company = tracker.get_slot('org')
        # company = company.lower()
        # company = company.replace(' ', "-")

        person = text.lower()

        # if environment == "http://127.0.0.1:8000":
        #
        #     with open('./jobassistant_coverletter/jobassistant_coverletter/job_application/resources/positions.json', 'r',
        #               encoding='utf-8') as f:
        #         position_data = json.load(f)
        # elif environment == "https://staging.jobassistant.com":
        #     position_data = json.loads(positions_object.get()['Body'].read())

        # industry = position_data[reconciled_position]['parent_industry']

        answers_to_general_questions = {}
        answers_to_custom_body_templates = {}

        if user_auth == "None":
            user_auth = False
            resume_data = {}
        else:
            resume_personal_url = environment + "/resume/personal-api/" + user_auth + "/"
            resume_experience_url = environment + "/resume/experience-api/" + user_auth + "/"
            resume_education_url = environment + "/resume/education-api/" + user_auth + "/"
            resume_reference_url = environment + "/resume/reference-api/" + user_auth + "/"

            personal_resume_data = requests.get(resume_personal_url, headers=headers)
            experience_resume_data = requests.get(resume_experience_url, headers=headers)
            education_resume_data = requests.get(resume_education_url, headers=headers)
            reference_resume_data = requests.get(resume_reference_url, headers=headers)

            user_auth = True

            if personal_resume_data.ok:

                personal_resume_data = json.loads(personal_resume_data.text)
                experience_resume_data = json.loads(experience_resume_data.text)
                education_resume_data = json.loads(education_resume_data.text)
                reference_resume_data = json.loads(reference_resume_data.text)

                experience_resume_data_list = []
                education_resume_data_list = []
                reference_resume_data_list = []

                if experience_resume_data != []:
                    print(experience_resume_data)
                    for experience in experience_resume_data:
                        experience_resume_data_list.append(experience)
                if education_resume_data != []:
                    for education in education_resume_data:
                        education_resume_data_list.append(education)
                if reference_resume_data != []:
                    for reference in reference_resume_data:
                        reference_resume_data_list.append(reference)
                if experience_resume_data == [] or education_resume_data == [] or reference_resume_data == []:
                    resume_data = {}
                else:
                    resume_data = personal_resume_data
                    resume_data['experience'] = experience_resume_data_list
                    resume_data['education'] = education_resume_data_list
                    resume_data['referees'] = reference_resume_data_list
                    print(resume_data)
            else:
                resume_data = {}

        position_industry = cover_letter.get_job_industry(reconciled_position)
        position_sub_industry = cover_letter.get_job_sub_industry(reconciled_position)

        buttons = [
            {'title': 'yes, let me personalize it', 'payload': 'yes'},
            {'title': 'no, thank you', 'payload': 'no'},
        ]

        template, pdf_template_components, diagnostic_report_output = cover_letter.write_cover_letter(
            company_raw=company,  # Entity extracted from chat passed from Rasa
            position_title=reconciled_position,  # Entity extracted from chat passed from Rasa
            raw_position=raw_position,
            position_ad=job_ad,  # Entity extracted from chat passed from Rasa
            contact=person,  # Entity extracted from chat passed from Rasa
            position_industry=position_industry,
            # Done through API in Rasa Custom Actions after reconciling position- related industry
            position_sub_industry=position_sub_industry,
            # Done through API in Rasa Custom Actions after reconciling position- related sub ind
            user_id_diagnostics=user_id,
            resume=resume_data,  # Done through API in Rasa Custom Actions
            answers_to_general_questions=answers_to_general_questions,
            # For personalizing resume cover letter later, emtpy dic initiallya
            answers_to_custom_body_templates=answers_to_custom_body_templates
            # For personalizing resume cover letter later, emtpy dic initially
        )

        template_json = json.dumps(template)

        data = {
            "sender": user_id,
            "data": template_json
        }

        # post_template_url = "http://staging.jobassistant.com/cover-letter-api/create-basic-cover-letter/"
        # requests.post(post_template_url, headers=headers, data=data)

        dispatcher.utter_button_message(
            "Here's your cover letter so far: " + '"' + template + '."' + "\n Would you like to personalise this cover letter?",
            buttons
        )

        return [
            SlotSet('user_auth', user_auth),
            SlotSet('sender_id', user_id),
            SlotSet('person', text),
        ]


class AskSignUp(Action):
    def name(self):
        return "action_ask_signup"

    def run(self, dispatcher: CollectingDispatcher, tracker: Tracker, domain: Dict[Text, Any]) -> List[Dict[Text, Any]]:
        text = tracker.current_state()['latest_message']['text']
        # text = text.replace('/', '')

        print(text)
        # user_id = (tracker.current_state())["sender_id"]
        dispatcher.utter_message("Please sign up or log in first before continuing.")

        return []


class SetGeneralQuestions(Action):
    def name(self):
        return "action_set_general_questions"

    def run(self, dispatcher: CollectingDispatcher, tracker: Tracker, domain: Dict[Text, Any]) -> List[Dict[Text, Any]]:
        # text = tracker.current_state()['latest_message']['text']
        # print(text)
        reconciled_position = tracker.get_slot('reconciled_job')
        reconciled_position = reconciled_position.lower()
        company = tracker.get_slot('org')

        general_question_random_num = random.randint(2, 3)

        general_questions_obj = get_general_questions(reconciled_position, company,
                                              general_question_random_num)  # position, company, NUMBER_OF_GENERAL_QUESTIONS

        general_questions = []
        general_qu_leadins = []

        for i in range(0, general_question_random_num):
            general_questions.append(general_questions_obj['q{}'.format(i+1)]['question'])
            general_qu_leadins.append(general_questions_obj['q{}'.format(i+1)]['lead_in'])

        general_question_random_num_float = float(general_question_random_num)

        print("GENERAL QUESTIONS: ")
        print(general_questions)

        print("GENERAL QUESTIONS LEADINS: ")
        print(general_qu_leadins)

        num_of_general_qu = len(general_questions)

        num_of_general_question_slot_name = ""

        if num_of_general_qu == 2:
            num_of_general_question_slot_name = 'job_two_general_question_required'
        elif num_of_general_qu == 3:
            num_of_general_question_slot_name = 'job_three_general_question_required'

        print('SLOT NAMES:')

        print(num_of_general_question_slot_name)

        return [
            SlotSet('job_general_questions', general_questions),
            SlotSet(num_of_general_question_slot_name, True),
            SlotSet('general_questions_lead_ins', general_qu_leadins),
        ]


class SetSpecialistQuestions(Action):
    def name(self):
        return "action_set_specialist_questions"

    def run(self, dispatcher: CollectingDispatcher, tracker: Tracker, domain: Dict[Text, Any]) -> List[Dict[Text, Any]]:
        # text = tracker.current_state()['latest_message']['text']
        # print(text)
        reconciled_position = tracker.get_slot('reconciled_job')
        reconciled_position = reconciled_position.lower()
        company = tracker.get_slot('org')

        # general_question_random_num = random.randint(2, 3)
        specialist_question_random_num = random.randint(2, 5)

        random_number_of_specialist_questions, specialist_questions_obj = get_position_questions(reconciled_position, specialist_question_random_num)
        print(specialist_questions_obj)

        specialist_questions = []  # questions_obj[0]['question'], questions_obj[1]['question'],
        specialist_questions_ids = []

        list_questions_detailed = []
        text_questions_detailed = []
        button_questions_detailed = []

        list_questions = []
        text_questions = []
        button_questions = []

        for qu in specialist_questions_obj:
            specialist_questions.append(qu['question'])
            question = qu['question']
            qu_id = qu['id']
            specialist_questions_ids.append(qu_id)
            id = str(qu_id)
            # if qu['type'] == 'button':
            #     type = 'button'
            #     buttons = qu['fillers']
            #     obj = "{'question':" + "'" + question + "'" + ", 'buttons':" + buttons + ", 'id': " + "'" + id + "'" + ", 'type': " + "'" + type + "'" + "}"
            #     print(obj)
            #     button_questions_detailed.append(obj)
            #     button_questions.append(question)
            if qu['type'] == 'list':
                type = 'list'
                obj = "{'question':" + "'" + question + "'" + ", 'id': " + "'" + id + "'" + ", 'type': " + "'" + type + "'" + "}"  # "{'question': 'test', 'id': 4, 'type': 'list'}"
                list_questions_detailed.append(obj)
                list_questions.append(question)
                print(list_questions)
            elif qu['type'] == 'text':
                type = 'text'
                obj = "{'question':" + "'" + question + "'" + ", 'id': " + "'" + id + "'" + ", 'type': " + "'" + type + "'" + "}"
                text_questions_detailed.append(obj)
                text_questions.append(question)

        print("SPECIALIST QUESTIONS: ")
        print(specialist_questions)

        print('IDS for spec qus:')
        print(specialist_questions_ids)


        num_of_specialist_question_slot_name = ""

        if random_number_of_specialist_questions == 2:
            num_of_specialist_question_slot_name = 'job_two_specialist_question_required'
        elif random_number_of_specialist_questions == 3:
            num_of_specialist_question_slot_name = 'job_three_specialist_question_required'
        elif random_number_of_specialist_questions == 4:
            num_of_specialist_question_slot_name = 'job_four_specialist_question_required'
        elif random_number_of_specialist_questions == 5:
            num_of_specialist_question_slot_name = 'job_five_specialist_question_required'

        print('SLOT NAMES:')

        print(num_of_specialist_question_slot_name)

        return [
            SlotSet('job_specialist_questions', specialist_questions),
            SlotSet('list_type_questions', list_questions),
            SlotSet('text_type_questions', text_questions),
            SlotSet('button_type_questions', button_questions),
            SlotSet(num_of_specialist_question_slot_name, True),
            SlotSet('specialist_list_questions_with_ids', list_questions_detailed),
            SlotSet('specialist_text_questions_with_ids', text_questions_detailed),
            SlotSet('specialist_button_questions_with_ids', button_questions_detailed),
            SlotSet('specialist_questions_ids', specialist_questions_ids),
        ]


class StoreAnswer(Action):
    def name(self):
        return "action_store_answer"

    def run(self, dispatcher: CollectingDispatcher, tracker: Tracker, domain: Dict[Text, Any]) -> List[Dict[Text, Any]]:
        text = tracker.current_state()['latest_message']['text']
        # text = text.replace('/', '')

        print('Test: inside action store answer')
        return [

        ]


class FirstGeneralQuestionOutOfThree(Action):
    def name(self):
        return "action_ask_first_general_question_out_of_three"

    def run(self, dispatcher: CollectingDispatcher, tracker: Tracker, domain: Dict[Text, Any]) -> List[Dict[Text, Any]]:
        questions = tracker.get_slot('job_general_questions')
        print(questions)
        question = questions[0]
        print('first general question: ')
        print(question)
        dispatcher.utter_message(question)
        return [
            # FollowupAction('action_ask_second_general_question_out_of_three'),
        ]


class SecondGeneralQuestionOutOfThree(Action):
    def name(self):
        return "action_ask_second_general_question_out_of_three"

    def run(self, dispatcher: CollectingDispatcher, tracker: Tracker, domain: Dict[Text, Any]) -> List[Dict[Text, Any]]:
        text = tracker.current_state()['latest_message']['text']
        # text = text.replace('/', '')
        text = re.sub(r'(?<=[.,])(?=[^\s])', r' ', text)
        text_len = len(text)
        text = text[0:1].upper() + text[1:text_len]
        ginger_parser = parser.parse(text)
        grammar_data = "language=en-US&disabledRules=MORFOLOGIK_RULE_EN_US&enabledOnly=false&text=" + text
        grammar_url = "http://localhost:8081/v2/check"
        text_list = [text]
        profanity = predict_prob(text_list)
        questions = tracker.get_slot('job_general_questions')
        question = questions[1]
        num_of_general_questions = len(questions)
        no_string_list = ['no', 'nah', 'nope', 'no way', 'no way!', 'no!', 'nope!']

        general_questions = questions
        last_answered_question = questions[1]

        third_question_required = ""

        if profanity[0] > 0.7:
            dispatcher.utter_message('Please avoid profanities and try again.')
            return [UserUtteranceReverted()]
        else:
            ginger_parser_correction = ginger_parser.get('corrections')
            try:
                ginger_parser_correction_definition_1 = ginger_parser_correction[0]['definition']
                if ginger_parser_correction_definition_1 == "Accept space":
                    ginger_parser_correction_definition_1 = "Error ignore"
            except:
                ginger_parser_correction_definition_1 = "not in range"
            try:
                ginger_parser_correction_definition_2 = ginger_parser_correction[1]['definition']
                if ginger_parser_correction_definition_2 == "Accept space":
                    ginger_parser_correction_definition_2 = "Error ignore"
            except:
                ginger_parser_correction_definition_2 = "not in range"
            try:
                ginger_parser_correction_definition_3 = ginger_parser_correction[2]['definition']
                if ginger_parser_correction_definition_3 == "Accept space":
                    ginger_parser_correction_definition_3 = "Error ignore"
            except:
                ginger_parser_correction_definition_3 = "not in range"
            print(ginger_parser_correction_definition_1)
            print(ginger_parser_correction_definition_2)
            print(ginger_parser_correction_definition_3)
            text_lower = text.lower()
            if text_lower in no_string_list:
                dispatcher.utter_message(question)
                return [
                    SlotSet('last_answered_question', last_answered_question),
                    # SlotSet('job_third_general_question_required', third_question_required),
                    # FollowupAction('action_ask_third_general_question_out_of_three'),
                ]

            elif ginger_parser_correction != [] and (
                                ginger_parser_correction_definition_1 == "Error ignore" or ginger_parser_correction_definition_2 == "Error ignore" or ginger_parser_correction_definition_3 == "Error ignore"):
                print(ginger_parser)
                corrected_text = ginger_parser['result']
                if len(ginger_parser['corrections']) == 1:
                    message_with_corrections = "There is a mistake. Did you mean: '" + corrected_text + "'? If not, please type 'no' to ignore this suggestion and continue. Otherwise, please try again."
                else:
                    message_with_corrections = "There are mistakes. Did you mean: '" + corrected_text + "'? If not, please type 'no' to ignore this suggestion and continue. Otherwise, please try again."
                dispatcher.utter_message(message_with_corrections)
                return [
                    UserUtteranceReverted(),
                    SlotSet('job_answer_first_general', text),
                ]
            elif ginger_parser_correction == []:
                print('second general question: ')
                print(question)
                dispatcher.utter_message(question)
                return [
                    SlotSet('job_answer_first_general', text),
                    SlotSet('last_answered_question', last_answered_question),
                    # FollowupAction('action_ask_third_general_question_out_of_three'),
                ]
            else:
                grammar_check = requests.post(grammar_url, grammar_data)
                grammar_check_dic = json.loads(grammar_check.text)
                grammar_check_matches = grammar_check_dic.get('matches')
                if grammar_check_matches == []: # TODO: switch to grammar_check_matches != [] and else: Do this for all
                    print('all correct')
                    print(question)
                    dispatcher.utter_message(question)
                    return [
                        SlotSet('job_answer_first_general', text),
                        SlotSet('last_answered_question', last_answered_question),
                        # FollowupAction('action_ask_third_general_question_out_of_three'),
                    ]
                else:
                    messages = []
                    replacements = []
                    mistake_positions = []
                    mistake_lengths = []

                    matches = grammar_check_dic['matches']

                    for check in matches:
                        messages.append(check['message'])
                        try:
                            replacements.append(check['replacements'][0]['value'])
                        except:
                            replacements = []
                        mistake_positions.append(check['offset'])
                        mistake_lengths.append(check['length'])

                    if replacements != []:

                        number_of_mistakes = len(messages)

                        position_list = []

                        text_chunks = []

                        position_list_formatted = []

                        corrected_text = ""

                        corrected_message_intro = ""

                        if len(matches) >= 1:
                            if len(matches) == 1:
                                corrected_message_intro = "There is a mistake. "
                            else:
                                corrected_message_intro = "There are " + str(
                                    number_of_mistakes) + " grammatical mistakes. "

                            for i in range(0, len(mistake_positions)):
                                mistake_end = mistake_positions[i] + mistake_lengths[i]
                                position_list.append(mistake_positions[i])
                                position_list.append(mistake_end)

                            position_list.insert(0, 0)
                            position_list.insert(len(position_list), len(text))

                            for i in range(0, len(position_list), 2):
                                position_list_formatted.append([position_list[i], position_list[i + 1]])

                            for i in range(0, len(position_list_formatted)):
                                text_chunks.append(text[position_list_formatted[i][0]:position_list_formatted[i][1]])

                            for i in range(0, len(replacements)):
                                if i == (len(replacements) - 1):
                                    corrected_text += text_chunks[i] + replacements[i] + text_chunks[i + 1]
                                else:
                                    corrected_text += text_chunks[i] + replacements[i]

                        message_with_corrections = corrected_message_intro + "Did you mean: '" + corrected_text + "'? If not, please type 'no' to ignore this suggestion and continue. Otherwise, please try again."

                        dispatcher.utter_message(message_with_corrections)

                        return [
                            UserUtteranceReverted(),
                            SlotSet('job_answer_first_general', text),
                            SlotSet('last_answered_question', last_answered_question),
                        ]
                    else:
                        dispatcher.utter_message(messages[0])


class ThirdGeneralQuestionOutOfThree(Action):
    def name(self):
        return "action_ask_third_general_question_out_of_three"

    def run(self, dispatcher: CollectingDispatcher, tracker: Tracker, domain: Dict[Text, Any]) -> List[Dict[Text, Any]]:
        text = tracker.current_state()['latest_message']['text']
        # text = text.replace('/', '')
        text = re.sub(r'(?<=[.,])(?=[^\s])', r' ', text)
        text_len = len(text)
        text = text[0:1].upper() + text[1:text_len]
        ginger_parser = parser.parse(text)
        grammar_data = "language=en-US&disabledRules=MORFOLOGIK_RULE_EN_US&enabledOnly=false&text=" + text
        grammar_url = "http://localhost:8081/v2/check"
        text_list = [text]
        profanity = predict_prob(text_list)
        questions = tracker.get_slot('job_general_questions')
        question = questions[2]
        no_string_list = ['no', 'nah', 'nope', 'no way', 'no way!', 'no!', 'nope!']

        if profanity[0] > 0.7:
            dispatcher.utter_message('Please avoid profanities and try again.')
            return [
                UserUtteranceReverted()
            ]
        else:
            ginger_parser_correction = ginger_parser.get('corrections')
            try:
                ginger_parser_correction_definition_1 = ginger_parser_correction[0]['definition']
                if ginger_parser_correction_definition_1 == "Accept space":
                    ginger_parser_correction_definition_1 = "Error ignore"
            except:
                ginger_parser_correction_definition_1 = "not in range"
            try:
                ginger_parser_correction_definition_2 = ginger_parser_correction[1]['definition']
                if ginger_parser_correction_definition_2 == "Accept space":
                    ginger_parser_correction_definition_2 = "Error ignore"
            except:
                ginger_parser_correction_definition_2 = "not in range"
            try:
                ginger_parser_correction_definition_3 = ginger_parser_correction[2]['definition']
                if ginger_parser_correction_definition_3 == "Accept space":
                    ginger_parser_correction_definition_3 = "Error ignore"
            except:
                ginger_parser_correction_definition_3 = "not in range"

            print(ginger_parser_correction_definition_1)
            print(ginger_parser_correction_definition_2)
            print(ginger_parser_correction_definition_3)

            text_lower = text.lower()
            if text_lower in no_string_list:
                dispatcher.utter_message(question)
                return [
                    SlotSet('last_answered_question', question),
                    # FollowupAction('action_ask_first_random_specialist_question'),
                ]
            elif ginger_parser_correction != [] and (
                        ginger_parser_correction_definition_1 == "Error ignore" or ginger_parser_correction_definition_2 == "Error ignore" or ginger_parser_correction_definition_3 == "Error ignore"):
                print(ginger_parser)
                corrected_text = ginger_parser['result']

                if len(ginger_parser['corrections']) == 1:
                    message_with_corrections = "There is a mistake. Did you mean: '" + corrected_text + "'? If not, please type 'no' to ignore this suggestion and continue. Otherwise, please try again."
                else:
                    message_with_corrections = "There are mistakes. Did you mean: '" + corrected_text + "'? If not, please type 'no' to ignore this suggestion and continue. Otherwise, please try again."
                dispatcher.utter_message(message_with_corrections)
                return [
                    UserUtteranceReverted(),
                    SlotSet('job_answer_second_general', text),
                    SlotSet('last_answered_question', question),
                ]
            elif ginger_parser_correction == []:
                print('third general question: ')
                print(question)
                dispatcher.utter_message(question)
                return [
                    SlotSet('job_answer_second_general', text),
                    SlotSet('last_answered_question', question),
                    # FollowupAction('action_ask_first_random_specialist_question_out_of_five')
                ]
            else:
                grammar_check = requests.post(grammar_url, grammar_data)
                grammar_check_dic = json.loads(grammar_check.text)
                grammar_check_matches = grammar_check_dic.get('matches')
                if grammar_check_matches == []:
                    print('all correct')
                    print(question)
                    dispatcher.utter_message(question)
                    return [
                        SlotSet('job_answer_second_general', text),
                        SlotSet('last_answered_question', question),
                        # FollowupAction('action_ask_first_random_specialist_question_out_of_five')
                    ]
                else:
                    messages = []
                    replacements = []
                    mistake_positions = []
                    mistake_lengths = []

                    matches = grammar_check_dic['matches']

                    for check in matches:
                        messages.append(check['message'])
                        try:
                            replacements.append(check['replacements'][0]['value'])
                        except:
                            replacements = []
                        mistake_positions.append(check['offset'])
                        mistake_lengths.append(check['length'])

                    if replacements != []:

                        number_of_mistakes = len(messages)

                        position_list = []

                        text_chunks = []

                        position_list_formatted = []

                        corrected_text = ""

                        corrected_message_intro = ""

                        if len(matches) >= 1:
                            if len(matches) == 1:
                                corrected_message_intro = "There is a mistake. "
                            else:
                                corrected_message_intro = "There are " + str(
                                    number_of_mistakes) + " grammatical mistakes. "

                            for i in range(0, len(mistake_positions)):
                                mistake_end = mistake_positions[i] + mistake_lengths[i]
                                position_list.append(mistake_positions[i])
                                position_list.append(mistake_end)

                            position_list.insert(0, 0)
                            position_list.insert(len(position_list), len(text))

                            for i in range(0, len(position_list), 2):
                                position_list_formatted.append([position_list[i], position_list[i + 1]])

                            for i in range(0, len(position_list_formatted)):
                                text_chunks.append(text[position_list_formatted[i][0]:position_list_formatted[i][1]])

                            for i in range(0, len(replacements)):
                                if i == (len(replacements) - 1):
                                    corrected_text += text_chunks[i] + replacements[i] + text_chunks[i + 1]
                                else:
                                    corrected_text += text_chunks[i] + replacements[i]

                        message_with_corrections = corrected_message_intro + "Did you mean: '" + corrected_text + "'? If not, please type 'no' to ignore this suggestion and continue. Otherwise, please try again."

                        dispatcher.utter_message(message_with_corrections)

                        return [
                            UserUtteranceReverted(),
                            SlotSet('job_answer_second_general', text),
                            SlotSet('last_answered_question', question),
                        ]
                    else:
                        dispatcher.utter_message(messages[0])


class FirstGeneralQuestionOutOfTwo(Action):
    def name(self):
        return "action_ask_first_general_question_out_of_two"

    def run(self, dispatcher: CollectingDispatcher, tracker: Tracker, domain: Dict[Text, Any]) -> List[Dict[Text, Any]]:
        questions = tracker.get_slot('job_general_questions')
        print(questions)
        question = questions[0]
        print('first general question: ')
        print(question)
        dispatcher.utter_message(question)
        return [
            # FollowupAction('action_ask_second_general_question_out_of_two'),
        ]


class SecondGeneralQuestionOutOfTwo(Action):
    def name(self):
        return "action_ask_second_general_question_out_of_two"

    def run(self, dispatcher: CollectingDispatcher, tracker: Tracker, domain: Dict[Text, Any]) -> List[Dict[Text, Any]]:
        text = tracker.current_state()['latest_message']['text']
        # text = text.replace('/', '')
        text = re.sub(r'(?<=[.,])(?=[^\s])', r' ', text)
        text_len = len(text)
        text = text[0:1].upper() + text[1:text_len]
        ginger_parser = parser.parse(text)
        grammar_data = "language=en-US&disabledRules=MORFOLOGIK_RULE_EN_US&enabledOnly=false&text=" + text
        grammar_url = "http://localhost:8081/v2/check"
        text_list = [text]
        profanity = predict_prob(text_list)
        questions = tracker.get_slot('job_general_questions')
        question = questions[1]
        num_of_general_questions = len(questions)
        no_string_list = ['no', 'nah', 'nope', 'no way', 'no way!', 'no!', 'nope!']

        general_questions = questions
        last_answered_question = questions[1]



        if profanity[0] > 0.7:
            dispatcher.utter_message('Please avoid profanities and try again.')
            return [UserUtteranceReverted()]
        else:
            ginger_parser_correction = ginger_parser.get('corrections')
            try:
                ginger_parser_correction_definition_1 = ginger_parser_correction[0]['definition']
                if ginger_parser_correction_definition_1 == "Accept space":
                    ginger_parser_correction_definition_1 = "Error ignore"
            except:
                ginger_parser_correction_definition_1 = "not in range"
            try:
                ginger_parser_correction_definition_2 = ginger_parser_correction[1]['definition']
                if ginger_parser_correction_definition_2 == "Accept space":
                    ginger_parser_correction_definition_2 = "Error ignore"
            except:
                ginger_parser_correction_definition_2 = "not in range"
            try:
                ginger_parser_correction_definition_3 = ginger_parser_correction[2]['definition']
                if ginger_parser_correction_definition_3 == "Accept space":
                    ginger_parser_correction_definition_3 = "Error ignore"
            except:
                ginger_parser_correction_definition_3 = "not in range"
            print(ginger_parser_correction_definition_1)
            print(ginger_parser_correction_definition_2)
            print(ginger_parser_correction_definition_3)
            text_lower = text.lower()
            if text_lower in no_string_list:
                dispatcher.utter_message(question)
                return [
                    # SlotSet('last_answered_question', last_answered_question),
                    # FollowupAction('action_ask_first_random_specialist_question_out_of_five'),
                ]

            elif ginger_parser_correction != [] and (
                                ginger_parser_correction_definition_1 == "Error ignore" or ginger_parser_correction_definition_2 == "Error ignore" or ginger_parser_correction_definition_3 == "Error ignore"):
                print(ginger_parser)
                corrected_text = ginger_parser['result']
                if len(ginger_parser['corrections']) == 1:
                    message_with_corrections = "There is a mistake. Did you mean: '" + corrected_text + "'? If not, please type 'no' to ignore this suggestion and continue. Otherwise, please try again."
                else:
                    message_with_corrections = "There are mistakes. Did you mean: '" + corrected_text + "'? If not, please type 'no' to ignore this suggestion and continue. Otherwise, please try again."
                dispatcher.utter_message(message_with_corrections)
                return [
                    UserUtteranceReverted(),
                    SlotSet('job_answer_first_general', text),
                    SlotSet('last_answered_question', last_answered_question),
                ]
            elif ginger_parser_correction == []:
                print('second general question: ')
                print(question)
                dispatcher.utter_message(question)
                return [
                    SlotSet('job_answer_first_general', text),
                    SlotSet('last_answered_question', last_answered_question),
                    # FollowupAction('action_ask_first_random_specialist_question_out_of_five'),
                ]
            else:
                grammar_check = requests.post(grammar_url, grammar_data)
                grammar_check_dic = json.loads(grammar_check.text)
                grammar_check_matches = grammar_check_dic.get('matches')
                if grammar_check_matches == []: # TODO: switch to grammar_check_matches != [] and else: Do this for all
                    print('all correct')
                    print(question)
                    dispatcher.utter_message(question)
                    return [
                        SlotSet('job_answer_first_general', text),
                        SlotSet('last_answered_question', last_answered_question),
                        # FollowupAction('action_ask_first_random_specialist_question_out_of_five'),
                    ]
                else:
                    messages = []
                    replacements = []
                    mistake_positions = []
                    mistake_lengths = []

                    matches = grammar_check_dic['matches']

                    for check in matches:
                        messages.append(check['message'])
                        try:
                            replacements.append(check['replacements'][0]['value'])
                        except:
                            replacements = []
                        mistake_positions.append(check['offset'])
                        mistake_lengths.append(check['length'])

                    if replacements != []:

                        number_of_mistakes = len(messages)

                        position_list = []

                        text_chunks = []

                        position_list_formatted = []

                        corrected_text = ""

                        corrected_message_intro = ""

                        if len(matches) >= 1:
                            if len(matches) == 1:
                                corrected_message_intro = "There is a mistake. "
                            else:
                                corrected_message_intro = "There are " + str(
                                    number_of_mistakes) + " grammatical mistakes. "

                            for i in range(0, len(mistake_positions)):
                                mistake_end = mistake_positions[i] + mistake_lengths[i]
                                position_list.append(mistake_positions[i])
                                position_list.append(mistake_end)

                            position_list.insert(0, 0)
                            position_list.insert(len(position_list), len(text))

                            for i in range(0, len(position_list), 2):
                                position_list_formatted.append([position_list[i], position_list[i + 1]])

                            for i in range(0, len(position_list_formatted)):
                                text_chunks.append(text[position_list_formatted[i][0]:position_list_formatted[i][1]])

                            for i in range(0, len(replacements)):
                                if i == (len(replacements) - 1):
                                    corrected_text += text_chunks[i] + replacements[i] + text_chunks[i + 1]
                                else:
                                    corrected_text += text_chunks[i] + replacements[i]

                        message_with_corrections = corrected_message_intro + "Did you mean: '" + corrected_text + "'? If not, please type 'no' to ignore this suggestion and continue. Otherwise, please try again."

                        dispatcher.utter_message(message_with_corrections)

                        return [
                            UserUtteranceReverted(),
                            SlotSet('job_answer_first_general', text),
                            SlotSet('last_answered_question', last_answered_question),
                        ]
                    else:
                        dispatcher.utter_message(messages[0])


class FirstRandomSpecialistQuestionOutOfFive(Action):
    def name(self):
        return "action_ask_first_random_specialist_question_out_of_five"

    def run(self, dispatcher: CollectingDispatcher, tracker: Tracker, domain: Dict[Text, Any]) -> List[Dict[Text, Any]]:
        text = tracker.current_state()['latest_message']['text']
        # text = text.replace('/', '')
        text = re.sub(r'(?<=[.,])(?=[^\s])', r' ', text)
        text_len = len(text)
        text = text[0:1].upper() + text[1:text_len]
        user_id = (tracker.current_state())["sender_id"]
        ginger_parser = parser.parse(text)
        grammar_data = "language=en-US&disabledRules=MORFOLOGIK_RULE_EN_US&enabledOnly=false&text=" + text
        grammar_url = "http://localhost:8081/v2/check"

        text_questions = tracker.get_slot('text_type_questions')
        list_questions = tracker.get_slot('list_type_questions')
        button_questions = tracker.get_slot('specialist_button_questions_with_ids')
        questions = tracker.get_slot('job_specialist_questions')
        question = questions[0]

        general_questions = tracker.get_slot('job_general_questions')
        last_answered_specialist_question = tracker.get_slot('last_answered_question')

        for question_item in general_questions:
            if last_answered_specialist_question == question_item:
                question_num = general_questions.index(question_item) + 1
                if question_num == 2:
                    general_answer_slot = 'job_answer_second_general'
                    # return SlotSet('job_answer_second_specialist', text)
                elif question_num == 3:
                    general_answer_slot = 'job_answer_third_general'
                    # return SlotSet('job_answer_third_specialist', text)

        print("text questions = ", text_questions)
        print("button questions = ", button_questions)
        print("list_questions", list_questions)

        text_list = [text]
        profanity = predict_prob(text_list)
        no_string_list = ['no', 'nah', 'nope', 'no way', 'no way!', 'no!', 'nope!']

        general_job_answer_slot = ""

        print("DEBUG general_job_answer_slot:")
        print(general_job_answer_slot)

        if profanity[0] > 0.7:
            dispatcher.utter_message('Please avoid profanities and try again.')
            return [UserUtteranceReverted()]
        else:
            ginger_parser_correction = ginger_parser.get('corrections')
            try:
                ginger_parser_correction_definition_1 = ginger_parser_correction[0]['definition']
                if ginger_parser_correction_definition_1 == "Accept space":
                    ginger_parser_correction_definition_1 = "Error ignore"
            except:
                ginger_parser_correction_definition_1 = "not in range"
            try:
                ginger_parser_correction_definition_2 = ginger_parser_correction[1]['definition']
                if ginger_parser_correction_definition_2 == "Accept space":
                    ginger_parser_correction_definition_2 = "Error ignore"
            except:
                ginger_parser_correction_definition_2 = "not in range"
            try:
                ginger_parser_correction_definition_3 = ginger_parser_correction[2]['definition']
                if ginger_parser_correction_definition_3 == "Accept space":
                    ginger_parser_correction_definition_3 = "Error ignore"
            except:
                ginger_parser_correction_definition_3 = "not in range"
            print(ginger_parser_correction_definition_1)
            print(ginger_parser_correction_definition_2)
            print(ginger_parser_correction_definition_3)
            # grammar_check = requests.post(grammar_url, grammar_data)
            # grammar_check_dic = json.loads(grammar_check.text)
            text_lower = text.lower()
            if text_lower in no_string_list:
                dispatcher.utter_message(question)
                return [
                    SlotSet('last_answered_question', question),
                    # FollowupAction('action_ask_second_random_specialist_question_out_of_five'),
                ]
            elif ginger_parser_correction != [] and (
                                ginger_parser_correction_definition_1 == "Error ignore" or ginger_parser_correction_definition_2 == "Error ignore" or ginger_parser_correction_definition_3 == "Error ignore"):
                print(ginger_parser)
                corrected_text = ginger_parser['result']
                if len(ginger_parser['corrections']) == 1:
                    message_with_corrections = "There is a mistake. Did you mean: '" + corrected_text + "'? If not, please type 'no' to ignore this suggestion and continue. Otherwise, please try again."
                else:
                    message_with_corrections = "There are mistakes. Did you mean: '" + corrected_text + "'? If not, please type 'no' to ignore this suggestion and continue. Otherwise, please try again."
                dispatcher.utter_message(message_with_corrections)
                return [
                    UserUtteranceReverted(),
                    SlotSet('last_answered_question', question),
                    SlotSet(general_answer_slot, text),
                ]
            elif ginger_parser_correction == []:
                print('second general question: ')
                print(question)
                dispatcher.utter_message(question)
                return [
                    SlotSet('last_answered_question', question),
                    SlotSet(general_answer_slot, text),
                    FollowupAction('action_ask_second_random_specialist_question_out_of_five'),
                ]
            else:
                grammar_check = requests.post(grammar_url, grammar_data)
                grammar_check_dic = json.loads(grammar_check.text)
                grammar_check_matches = grammar_check_dic.get('matches')
                if grammar_check_matches == []:
                    print('first specialist question: ')
                    print(question)
                    dispatcher.utter_message(question)
                    return [
                        SlotSet('last_answered_question', question),
                        SlotSet(general_answer_slot, text),
                        # FollowupAction('action_ask_second_random_specialist_question_out_of_five'),
                    ]
                else:
                    messages = []
                    replacements = []
                    mistake_positions = []
                    mistake_lengths = []

                    matches = grammar_check_dic['matches']

                    for check in matches:
                        messages.append(check['message'])
                        try:
                            replacements.append(check['replacements'][0]['value'])
                        except:
                            replacements = []
                        mistake_positions.append(check['offset'])
                        mistake_lengths.append(check['length'])

                    if replacements != []:

                        number_of_mistakes = len(messages)

                        position_list = []

                        text_chunks = []

                        position_list_formatted = []

                        corrected_text = ""

                        corrected_message_intro = ""

                        if len(matches) >= 1:
                            if len(matches) == 1:
                                corrected_message_intro = "There is a mistake. "
                            else:
                                corrected_message_intro = "There are " + str(
                                    number_of_mistakes) + " grammatical mistakes. "

                            for i in range(0, len(mistake_positions)):
                                mistake_end = mistake_positions[i] + mistake_lengths[i]
                                position_list.append(mistake_positions[i])
                                position_list.append(mistake_end)

                            position_list.insert(0, 0)
                            position_list.insert(len(position_list), len(text))

                            for i in range(0, len(position_list), 2):
                                position_list_formatted.append([position_list[i], position_list[i + 1]])

                            for i in range(0, len(position_list_formatted)):
                                text_chunks.append(text[position_list_formatted[i][0]:position_list_formatted[i][1]])

                            for i in range(0, len(replacements)):
                                if i == (len(replacements) - 1):
                                    corrected_text += text_chunks[i] + replacements[i] + text_chunks[i + 1]
                                else:
                                    corrected_text += text_chunks[i] + replacements[i]

                        message_with_corrections = corrected_message_intro + "Did you mean: '" + corrected_text + "'? If not, please type 'no' to ignore this suggestion and continue. Otherwise, please try again."

                        dispatcher.utter_message(message_with_corrections)

                        return [
                            UserUtteranceReverted(),
                            SlotSet('last_answered_question', question),
                            SlotSet(general_answer_slot, text),
                        ]

                    else:
                        dispatcher.utter_message(messages[0])


class SecondRandomSpecialistQuestionOutOfFive(Action):
    def name(self):
        return "action_ask_second_random_specialist_question_out_of_five"

    def run(self, dispatcher: CollectingDispatcher, tracker: Tracker, domain: Dict[Text, Any]) -> List[Dict[Text, Any]]:
        text = tracker.current_state()['latest_message']['text']
        # text = text.replace('/', '')
        text = re.sub(r'(?<=[.,])(?=[^\s])', r' ', text)
        text_len = len(text)
        text = text[0:1].upper() + text[1:text_len]
        grammar_data = "language=en-US&disabledRules=MORFOLOGIK_RULE_EN_US&enabledOnly=false&text=" + text
        grammar_url = "http://localhost:8081/v2/check"
        ginger_parser = parser.parse(text)
        questions = tracker.get_slot('job_specialist_questions')
        question = questions[1]
        text_list = [text]
        profanity = predict_prob(text_list)

        no_string_list = ['no', 'nah', 'nope', 'no way', 'no way!', 'no!', 'nope!']
        if profanity[0] > 0.7:
            dispatcher.utter_message('Please avoid profanities and try again.')
            return [
                UserUtteranceReverted()
            ]
        else:
            ginger_parser_correction = ginger_parser.get('corrections')
            try:
                ginger_parser_correction_definition_1 = ginger_parser_correction[0]['definition']
                if ginger_parser_correction_definition_1 == "Accept space":
                    ginger_parser_correction_definition_1 = "Error ignore"
            except:
                ginger_parser_correction_definition_1 = "not in range"
            try:
                ginger_parser_correction_definition_2 = ginger_parser_correction[1]['definition']
                if ginger_parser_correction_definition_2 == "Accept space":
                    ginger_parser_correction_definition_2 = "Error ignore"
            except:
                ginger_parser_correction_definition_2 = "not in range"
            try:
                ginger_parser_correction_definition_3 = ginger_parser_correction[2]['definition']
                if ginger_parser_correction_definition_3 == "Accept space":
                    ginger_parser_correction_definition_3 = "Error ignore"
            except:
                ginger_parser_correction_definition_3 = "not in range"
            print(ginger_parser_correction_definition_1)
            print(ginger_parser_correction_definition_2)
            print(ginger_parser_correction_definition_3)

            text_lower = text.lower()
            if text_lower in no_string_list:
                dispatcher.utter_message(question)
                return [
                    SlotSet('last_answered_question', question),
                    # FollowupAction('action_ask_third_random_specialist_question_out_of_five'),
                ]
            elif ginger_parser_correction != [] and (
                                ginger_parser_correction_definition_1 == "Error ignore" or ginger_parser_correction_definition_2 == "Error ignore" or ginger_parser_correction_definition_3 == "Error ignore"):
                print(ginger_parser)
                corrected_text = ginger_parser['result']
                if len(ginger_parser['corrections']) == 1:
                    message_with_corrections = "There is a mistake. Did you mean: '" + corrected_text + "'? If not, please type 'no' to ignore this suggestion and continue. Otherwise, please try again."
                else:
                    message_with_corrections = "There are mistakes. Did you mean: '" + corrected_text + "'? If not, please type 'no' to ignore this suggestion and continue. Otherwise, please try again."
                dispatcher.utter_message(message_with_corrections)
                return [
                    UserUtteranceReverted(),
                    SlotSet('job_answer_first_specialist', text),
                    SlotSet('last_answered_question', question),
                ]
            elif ginger_parser_correction == []:
                print('second general question: ')
                print(question)
                dispatcher.utter_message(question)
                return [
                    SlotSet('last_answered_question', question),
                    SlotSet('job_answer_first_specialist', text),
                    # FollowupAction('action_ask_third_random_specialist_question_out_of_five'),
                ]
            else:
                grammar_check = requests.post(grammar_url, grammar_data)
                grammar_check_dic = json.loads(grammar_check.text)
                grammar_check_matches = grammar_check_dic.get('matches')
                if grammar_check_matches == []:
                    print('second specialist question: ')
                    print(question)
                    dispatcher.utter_message(question)
                    return [
                        SlotSet('last_answered_question', question),
                        SlotSet('job_answer_first_specialist', text),
                        # FollowupAction('action_ask_third_random_specialist_question_out_of_five'),
                    ]
                else:
                    messages = []
                    replacements = []
                    mistake_positions = []
                    mistake_lengths = []

                    matches = grammar_check_dic['matches']

                    for check in matches:
                        messages.append(check['message'])
                        try:
                            replacements.append(check['replacements'][0]['value'])
                        except:
                            replacements = []
                        mistake_positions.append(check['offset'])
                        mistake_lengths.append(check['length'])

                    if replacements != []:

                        number_of_mistakes = len(messages)

                        position_list = []

                        text_chunks = []

                        position_list_formatted = []

                        corrected_text = ""

                        corrected_message_intro = ""

                        if len(matches) >= 1:
                            if len(matches) == 1:
                                corrected_message_intro = "There is a  mistake. "
                            else:
                                corrected_message_intro = "There are " + str(
                                    number_of_mistakes) + " grammatical mistakes. "

                            for i in range(0, len(mistake_positions)):
                                mistake_end = mistake_positions[i] + mistake_lengths[i]
                                position_list.append(mistake_positions[i])
                                position_list.append(mistake_end)

                            position_list.insert(0, 0)
                            position_list.insert(len(position_list), len(text))

                            for i in range(0, len(position_list), 2):
                                position_list_formatted.append([position_list[i], position_list[i + 1]])

                            for i in range(0, len(position_list_formatted)):
                                text_chunks.append(text[position_list_formatted[i][0]:position_list_formatted[i][1]])

                            for i in range(0, len(replacements)):
                                if i == (len(replacements) - 1):
                                    corrected_text += text_chunks[i] + replacements[i] + text_chunks[i + 1]
                                else:
                                    corrected_text += text_chunks[i] + replacements[i]

                        message_with_corrections = corrected_message_intro + "Did you mean: '" + corrected_text + "'? If not, please type 'no' to ignore this suggestion and continue. Otherwise, please try again."

                        dispatcher.utter_message(message_with_corrections)

                        return [
                            UserUtteranceReverted(),
                            SlotSet('job_answer_first_specialist', text),
                            SlotSet('last_answered_question', question),
                        ]
                    else:
                        dispatcher.utter_message(messages[0])


class ThirdRandomSpecialistQuestionOutOfFive(Action):
    def name(self):
        return "action_ask_third_random_specialist_question_out_of_five"

    def run(self, dispatcher: CollectingDispatcher, tracker: Tracker, domain: Dict[Text, Any]) -> List[Dict[Text, Any]]:
        text = tracker.current_state()['latest_message']['text']
        # text = text.replace('/', '')
        text = re.sub(r'(?<=[.,])(?=[^\s])', r' ', text)
        text_len = len(text)
        text = text[0:1].upper() + text[1:text_len]
        grammar_data = "language=en-US&disabledRules=MORFOLOGIK_RULE_EN_US&enabledOnly=false&text=" + text
        grammar_url = "http://localhost:8081/v2/check"
        ginger_parser = parser.parse(text)
        questions = tracker.get_slot('job_specialist_questions')
        question = questions[2]

        text_list = [text]
        profanity = predict_prob(text_list)

        no_string_list = ['no', 'nah', 'nope', 'no way', 'no way!', 'no!', 'nope!']
        if profanity[0] > 0.7:
            dispatcher.utter_message('Please avoid profanities and try again.')
            return [
                UserUtteranceReverted(),
            ]
        else:
            ginger_parser_correction = ginger_parser.get('corrections')
            try:
                ginger_parser_correction_definition_1 = ginger_parser_correction[0]['definition']
                if ginger_parser_correction_definition_1 == "Accept space":
                    ginger_parser_correction_definition_1 = "Error ignore"
            except:
                ginger_parser_correction_definition_1 = "not in range"
            try:
                ginger_parser_correction_definition_2 = ginger_parser_correction[1]['definition']
                if ginger_parser_correction_definition_2 == "Accept space":
                    ginger_parser_correction_definition_2 = "Error ignore"
            except:
                ginger_parser_correction_definition_2 = "not in range"
            try:
                ginger_parser_correction_definition_3 = ginger_parser_correction[2]['definition']
                if ginger_parser_correction_definition_3 == "Accept space":
                    ginger_parser_correction_definition_3 = "Error ignore"
            except:
                ginger_parser_correction_definition_3 = "not in range"
            print(ginger_parser_correction_definition_1)
            print(ginger_parser_correction_definition_2)
            print(ginger_parser_correction_definition_3)

            text_lower = text.lower()
            if text_lower in no_string_list:
                dispatcher.utter_message(question)
                return [
                    SlotSet('last_answered_question', question),
                    # FollowupAction('action_ask_fourth_random_specialist_question_out_of_five'),
                ]
            elif ginger_parser_correction != [] and (
                                ginger_parser_correction_definition_1 == "Error ignore" or ginger_parser_correction_definition_2 == "Error ignore" or ginger_parser_correction_definition_3 == "Error ignore"):
                print(ginger_parser)
                corrected_text = ginger_parser['result']
                if len(ginger_parser['corrections']) == 1:
                    message_with_corrections = "There is a mistake. Did you mean: '" + corrected_text + "'? If not, please type 'no' to ignore this suggestion and continue. Otherwise, please try again."
                else:
                    message_with_corrections = "There are mistakes. Did you mean: '" + corrected_text + "'? If not, please type 'no' to ignore this suggestion and continue. Otherwise, please try again."
                dispatcher.utter_message(message_with_corrections)
                return [
                    UserUtteranceReverted(),
                    SlotSet('job_answer_second_specialist', text),
                    SlotSet('last_answered_question', question),
                ]
            elif ginger_parser_correction == []:
                print('second general question: ')
                print(question)
                dispatcher.utter_message(question)
                return [
                    SlotSet('job_answer_second_specialist', text),
                    SlotSet('last_answered_question', question),
                    # FollowupAction('action_ask_fourth_random_specialist_question_out_of_five'),
                ]
            else:
                grammar_check = requests.post(grammar_url, grammar_data)
                grammar_check_dic = json.loads(grammar_check.text)
                grammar_check_matches = grammar_check_dic.get('matches')
                if grammar_check_matches == []:
                    print('second specialist question: ')
                    print(question)
                    dispatcher.utter_message(question)
                    return [
                        SlotSet('job_answer_second_specialist', text),
                        SlotSet('last_answered_question', question),
                        # FollowupAction('action_ask_fourth_random_specialist_question_out_of_five'),
                    ]
                else:
                    messages = []
                    replacements = []
                    mistake_positions = []
                    mistake_lengths = []

                    matches = grammar_check_dic['matches']

                    for check in matches:
                        messages.append(check['message'])
                        try:
                            replacements.append(check['replacements'][0]['value'])
                        except:
                            replacements = []
                        mistake_positions.append(check['offset'])
                        mistake_lengths.append(check['length'])

                    if replacements != []:

                        number_of_mistakes = len(messages)

                        position_list = []

                        text_chunks = []

                        position_list_formatted = []

                        corrected_text = ""

                        corrected_message_intro = ""

                        if len(matches) >= 1:
                            if len(matches) == 1:
                                corrected_message_intro = "There is a  mistake. "
                            else:
                                corrected_message_intro = "There are " + str(
                                    number_of_mistakes) + " grammatical mistakes. "

                            for i in range(0, len(mistake_positions)):
                                mistake_end = mistake_positions[i] + mistake_lengths[i]
                                position_list.append(mistake_positions[i])
                                position_list.append(mistake_end)

                            position_list.insert(0, 0)
                            position_list.insert(len(position_list), len(text))

                            for i in range(0, len(position_list), 2):
                                position_list_formatted.append([position_list[i], position_list[i + 1]])

                            for i in range(0, len(position_list_formatted)):
                                text_chunks.append(text[position_list_formatted[i][0]:position_list_formatted[i][1]])

                            for i in range(0, len(replacements)):
                                if i == (len(replacements) - 1):
                                    corrected_text += text_chunks[i] + replacements[i] + text_chunks[i + 1]
                                else:
                                    corrected_text += text_chunks[i] + replacements[i]

                        message_with_corrections = corrected_message_intro + "Did you mean: '" + corrected_text + "'? If not, please type 'no' to ignore this suggestion and continue. Otherwise, please try again."

                        dispatcher.utter_message(message_with_corrections)

                        return [
                            UserUtteranceReverted(),
                            SlotSet('job_answer_second_specialist', text),
                            SlotSet('last_answered_question', question),
                        ]
                    else:
                        dispatcher.utter_message(messages[0])


class FourthRandomSpecialistQuestionOutOfFive(Action):
    def name(self):
        return "action_ask_fourth_random_specialist_question_out_of_five"

    def run(self, dispatcher: CollectingDispatcher, tracker: Tracker, domain: Dict[Text, Any]) -> List[Dict[Text, Any]]:
        text = tracker.current_state()['latest_message']['text']
        # text = text.replace('/', '')
        text = re.sub(r'(?<=[.,])(?=[^\s])', r' ', text)
        text_len = len(text)
        text = text[0:1].upper() + text[1:text_len]
        grammar_data = "language=en-US&disabledRules=MORFOLOGIK_RULE_EN_US&enabledOnly=false&text=" + text
        grammar_url = "http://localhost:8081/v2/check"
        ginger_parser = parser.parse(text)
        questions = tracker.get_slot('job_specialist_questions')
        question = questions[3]

        text_list = [text]
        profanity = predict_prob(text_list)

        no_string_list = ['no', 'nah', 'nope', 'no way', 'no way!', 'no!', 'nope!']
        if profanity[0] > 0.7:
            dispatcher.utter_message('Please avoid profanities and try again.')
            return [UserUtteranceReverted()]
        else:
            ginger_parser_correction = ginger_parser.get('corrections')
            try:
                ginger_parser_correction_definition_1 = ginger_parser_correction[0]['definition']
                if ginger_parser_correction_definition_1 == "Accept space":
                    ginger_parser_correction_definition_1 = "Error ignore"
            except:
                ginger_parser_correction_definition_1 = "not in range"
            try:
                ginger_parser_correction_definition_2 = ginger_parser_correction[1]['definition']
                if ginger_parser_correction_definition_2 == "Accept space":
                    ginger_parser_correction_definition_2 = "Error ignore"
            except:
                ginger_parser_correction_definition_2 = "not in range"
            try:
                ginger_parser_correction_definition_3 = ginger_parser_correction[2]['definition']
                if ginger_parser_correction_definition_3 == "Accept space":
                    ginger_parser_correction_definition_3 = "Error ignore"
            except:
                ginger_parser_correction_definition_3 = "not in range"
            print(ginger_parser_correction_definition_1)
            print(ginger_parser_correction_definition_2)
            print(ginger_parser_correction_definition_3)
            # grammar_check = requests.post(grammar_url, grammar_data)
            # grammar_check_dic = json.loads(grammar_check.text)
            text_lower = text.lower()
            if text_lower in no_string_list:
                dispatcher.utter_message(question)
                return [
                    SlotSet('last_answered_question', question),
                    # FollowupAction('action_ask_fifth_random_specialist_question_out_of_five'),
                ]
            elif ginger_parser_correction != [] and (
                                ginger_parser_correction_definition_1 == "Error ignore" or ginger_parser_correction_definition_2 == "Error ignore" or ginger_parser_correction_definition_3 == "Error ignore"):
                print(ginger_parser)
                corrected_text = ginger_parser['result']
                if len(ginger_parser['corrections']) == 1:
                    message_with_corrections = "There is a mistake. Did you mean: '" + corrected_text + "'? If not, please type 'no' to ignore this suggestion and continue. Otherwise, please try again."
                else:
                    message_with_corrections = "There are mistakes. Did you mean: '" + corrected_text + "'? If not, please type 'no' to ignore this suggestion and continue. Otherwise, please try again."
                dispatcher.utter_message(message_with_corrections)
                return [
                    UserUtteranceReverted(),
                    SlotSet('job_answer_third_specialist', text),
                    SlotSet('last_answered_question', question),
                ]
            elif ginger_parser_correction == []:
                print('second general question: ')
                print(question)
                dispatcher.utter_message(question)
                return [
                    SlotSet('job_answer_third_specialist', text),
                    SlotSet('last_answered_question', question),
                    # FollowupAction('action_ask_fifth_random_specialist_question_out_of_five'),
                ]
            else:
                grammar_check = requests.post(grammar_url, grammar_data)
                grammar_check_dic = json.loads(grammar_check.text)
                grammar_check_matches = grammar_check_dic.get('matches')
                if grammar_check_matches == []:
                    print('second specialist question: ')
                    print(question)
                    dispatcher.utter_message(question)
                    return [
                        SlotSet('job_answer_third_specialist', text),
                        SlotSet('last_answered_question', question),
                        # FollowupAction('action_ask_fifth_random_specialist_question_out_of_five'),
                    ]
                else:
                    messages = []
                    replacements = []
                    mistake_positions = []
                    mistake_lengths = []

                    matches = grammar_check_dic['matches']

                    for check in matches:
                        messages.append(check['message'])
                        try:
                            replacements.append(check['replacements'][0]['value'])
                        except:
                            replacements = []
                        mistake_positions.append(check['offset'])
                        mistake_lengths.append(check['length'])

                    if replacements != []:

                        number_of_mistakes = len(messages)

                        position_list = []

                        text_chunks = []

                        position_list_formatted = []

                        corrected_text = ""

                        corrected_message_intro = ""

                        if len(matches) >= 1:
                            if len(matches) == 1:
                                corrected_message_intro = "There is a  mistake. "
                            else:
                                corrected_message_intro = "There are " + str(
                                    number_of_mistakes) + " grammatical mistakes. "

                            for i in range(0, len(mistake_positions)):
                                mistake_end = mistake_positions[i] + mistake_lengths[i]
                                position_list.append(mistake_positions[i])
                                position_list.append(mistake_end)

                            position_list.insert(0, 0)
                            position_list.insert(len(position_list), len(text))

                            for i in range(0, len(position_list), 2):
                                position_list_formatted.append([position_list[i], position_list[i + 1]])

                            for i in range(0, len(position_list_formatted)):
                                text_chunks.append(text[position_list_formatted[i][0]:position_list_formatted[i][1]])

                            for i in range(0, len(replacements)):
                                if i == (len(replacements) - 1):
                                    corrected_text += text_chunks[i] + replacements[i] + text_chunks[i + 1]
                                else:
                                    corrected_text += text_chunks[i] + replacements[i]

                        message_with_corrections = corrected_message_intro + "Did you mean: '" + corrected_text + "'? If not, please type 'no' to ignore this suggestion and continue. Otherwise, please try again."

                        dispatcher.utter_message(message_with_corrections)

                        return [
                            UserUtteranceReverted(),
                            SlotSet('job_answer_third_specialist', text),
                            SlotSet('last_answered_question', question),
                        ]
                    else:
                        dispatcher.utter_message(messages[0])


class FifthRandomSpecialistQuestionOutOfFive(Action):
    def name(self):
        return "action_ask_fifth_random_specialist_question_out_of_five"

    def run(self, dispatcher: CollectingDispatcher, tracker: Tracker, domain: Dict[Text, Any]) -> List[Dict[Text, Any]]:
        text = tracker.current_state()['latest_message']['text']
        # text = text.replace('/', '')
        text = re.sub(r'(?<=[.,])(?=[^\s])', r' ', text)
        text_len = len(text)
        text = text[0:1].upper() + text[1:text_len]
        grammar_data = "language=en-US&disabledRules=MORFOLOGIK_RULE_EN_US&enabledOnly=false&text=" + text
        grammar_url = "http://localhost:8081/v2/check"
        ginger_parser = parser.parse(text)
        questions = tracker.get_slot('job_specialist_questions')
        question = questions[4]

        text_list = [text]
        profanity = predict_prob(text_list)

        no_string_list = ['no', 'nah', 'nope', 'no way', 'no way!', 'no!', 'nope!']
        if profanity[0] > 0.7:
            dispatcher.utter_message('Please avoid profanities and try again.')
            return [UserUtteranceReverted()]
        else:
            ginger_parser_correction = ginger_parser.get('corrections')
            try:
                ginger_parser_correction_definition_1 = ginger_parser_correction[0]['definition']
                if ginger_parser_correction_definition_1 == "Accept space":
                    ginger_parser_correction_definition_1 = "Error ignore"
            except:
                ginger_parser_correction_definition_1 = "not in range"
            try:
                ginger_parser_correction_definition_2 = ginger_parser_correction[1]['definition']
                if ginger_parser_correction_definition_2 == "Accept space":
                    ginger_parser_correction_definition_2 = "Error ignore"
            except:
                ginger_parser_correction_definition_2 = "not in range"
            try:
                ginger_parser_correction_definition_3 = ginger_parser_correction[2]['definition']
                if ginger_parser_correction_definition_3 == "Accept space":
                    ginger_parser_correction_definition_3 = "Error ignore"
            except:
                ginger_parser_correction_definition_3 = "not in range"
            print(ginger_parser_correction_definition_1)
            print(ginger_parser_correction_definition_2)
            print(ginger_parser_correction_definition_3)

            text_lower = text.lower()
            if text_lower in no_string_list:
                dispatcher.utter_message(question)
                return [
                    SlotSet('last_answered_question', question),
                    # FollowupAction('action_generate_detailed_cover_letter')
                ]
            elif ginger_parser_correction != [] and (
                                ginger_parser_correction_definition_1 == "Error ignore" or ginger_parser_correction_definition_2 == "Error ignore" or ginger_parser_correction_definition_3 == "Error ignore"):
                print(ginger_parser)
                corrected_text = ginger_parser['result']
                if len(ginger_parser['corrections']) == 1:
                    message_with_corrections = "There is a mistake. Did you mean: '" + corrected_text + "'? If not, please type 'no' to ignore this suggestion and continue. Otherwise, please try again."
                else:
                    message_with_corrections = "There are mistakes. Did you mean: '" + corrected_text + "'? If not, please type 'no' to ignore this suggestion and continue. Otherwise, please try again."
                dispatcher.utter_message(message_with_corrections)
                return [
                    UserUtteranceReverted(),
                    SlotSet('job_answer_fourth_specialist', text),
                    SlotSet('last_answered_question', question),
                ]
            elif ginger_parser_correction == []:
                print('second general question: ')
                print(question)
                dispatcher.utter_message(question)
                return [
                    SlotSet('job_answer_fourth_specialist', text),
                    SlotSet('last_answered_question', question),
                    # FollowupAction('action_generate_detailed_cover_letter')
                ]
            else:
                grammar_check = requests.post(grammar_url, grammar_data)
                grammar_check_dic = json.loads(grammar_check.text)
                grammar_check_matches = grammar_check_dic.get('matches')
                if grammar_check_matches == []:
                    print('second specialist question: ')
                    print(question)
                    dispatcher.utter_message(question)
                    return [
                        SlotSet('job_answer_fourth_specialist', text),
                        SlotSet('last_answered_question', question),
                        # FollowupAction('action_generate_detailed_cover_letter')
                    ]
                else:
                    messages = []
                    replacements = []
                    mistake_positions = []
                    mistake_lengths = []

                    matches = grammar_check_dic['matches']

                    for check in matches:
                        messages.append(check['message'])
                        try:
                            replacements.append(check['replacements'][0]['value'])
                        except:
                            replacements = []
                        mistake_positions.append(check['offset'])
                        mistake_lengths.append(check['length'])

                    if replacements != []:

                        number_of_mistakes = len(messages)

                        position_list = []

                        text_chunks = []

                        position_list_formatted = []

                        corrected_text = ""

                        corrected_message_intro = ""

                        if len(matches) >= 1:
                            if len(matches) == 1:
                                corrected_message_intro = "There is a  mistake. "
                            else:
                                corrected_message_intro = "There are " + str(
                                    number_of_mistakes) + " grammatical mistakes. "

                            for i in range(0, len(mistake_positions)):
                                mistake_end = mistake_positions[i] + mistake_lengths[i]
                                position_list.append(mistake_positions[i])
                                position_list.append(mistake_end)

                            position_list.insert(0, 0)
                            position_list.insert(len(position_list), len(text))

                            for i in range(0, len(position_list), 2):
                                position_list_formatted.append([position_list[i], position_list[i + 1]])

                            for i in range(0, len(position_list_formatted)):
                                text_chunks.append(text[position_list_formatted[i][0]:position_list_formatted[i][1]])

                            for i in range(0, len(replacements)):
                                if i == (len(replacements) - 1):
                                    corrected_text += text_chunks[i] + replacements[i] + text_chunks[i + 1]
                                else:
                                    corrected_text += text_chunks[i] + replacements[i]

                        message_with_corrections = corrected_message_intro + "Did you mean: '" + corrected_text + "'? If not, please type 'no' to ignore this suggestion and continue. Otherwise, please try again."

                        dispatcher.utter_message(message_with_corrections)

                        return [
                            UserUtteranceReverted(),
                            SlotSet('job_answer_fourth_specialist', text),
                            SlotSet('last_answered_question', question),
                        ]
                    else:
                        dispatcher.utter_message(messages[0])


class FirstRandomSpecialistQuestionOutOfFour(Action):
    def name(self):
        return "action_ask_first_random_specialist_question_out_of_four"

    def run(self, dispatcher: CollectingDispatcher, tracker: Tracker, domain: Dict[Text, Any]) -> List[Dict[Text, Any]]:
        text = tracker.current_state()['latest_message']['text']
        # text = text.replace('/', '')
        text = re.sub(r'(?<=[.,])(?=[^\s])', r' ', text)
        text_len = len(text)
        text = text[0:1].upper() + text[1:text_len]
        user_id = (tracker.current_state())["sender_id"]
        ginger_parser = parser.parse(text)
        grammar_data = "language=en-US&disabledRules=MORFOLOGIK_RULE_EN_US&enabledOnly=false&text=" + text
        grammar_url = "http://localhost:8081/v2/check"

        text_questions = tracker.get_slot('text_type_questions')
        list_questions = tracker.get_slot('list_type_questions')
        button_questions = tracker.get_slot('specialist_button_questions_with_ids')
        questions = tracker.get_slot('job_specialist_questions')
        question = questions[0]

        general_questions = tracker.get_slot('job_general_questions')
        last_answered_specialist_question = tracker.get_slot('last_answered_question')

        for question_item in general_questions:
            if last_answered_specialist_question == question_item:
                question_num = general_questions.index(question_item) + 1
                if question_num == 2:
                    general_answer_slot = 'job_answer_second_general'
                    # return SlotSet('job_answer_second_specialist', text)
                elif question_num == 3:
                    general_answer_slot = 'job_answer_third_general'
                    # return SlotSet('job_answer_third_specialist', text)

        print("text questions = ", text_questions)
        print("button questions = ", button_questions)
        print("list_questions", list_questions)

        text_list = [text]
        profanity = predict_prob(text_list)
        no_string_list = ['no', 'nah', 'nope', 'no way', 'no way!', 'no!', 'nope!']

        general_job_answer_slot = ""

        print("DEBUG general_job_answer_slot:")
        print(general_job_answer_slot)

        if profanity[0] > 0.7:
            dispatcher.utter_message('Please avoid profanities and try again.')
            return [UserUtteranceReverted()]
        else:
            ginger_parser_correction = ginger_parser.get('corrections')
            try:
                ginger_parser_correction_definition_1 = ginger_parser_correction[0]['definition']
                if ginger_parser_correction_definition_1 == "Accept space":
                    ginger_parser_correction_definition_1 = "Error ignore"
            except:
                ginger_parser_correction_definition_1 = "not in range"
            try:
                ginger_parser_correction_definition_2 = ginger_parser_correction[1]['definition']
                if ginger_parser_correction_definition_2 == "Accept space":
                    ginger_parser_correction_definition_2 = "Error ignore"
            except:
                ginger_parser_correction_definition_2 = "not in range"
            try:
                ginger_parser_correction_definition_3 = ginger_parser_correction[2]['definition']
                if ginger_parser_correction_definition_3 == "Accept space":
                    ginger_parser_correction_definition_3 = "Error ignore"
            except:
                ginger_parser_correction_definition_3 = "not in range"
            print(ginger_parser_correction_definition_1)
            print(ginger_parser_correction_definition_2)
            print(ginger_parser_correction_definition_3)
            # grammar_check = requests.post(grammar_url, grammar_data)
            # grammar_check_dic = json.loads(grammar_check.text)
            text_lower = text.lower()
            if text_lower in no_string_list:
                dispatcher.utter_message(question)
                return [
                    SlotSet('last_answered_question', question),
                    # FollowupAction('action_ask_second_random_specialist_question_out_of_four'),
                ]
            elif ginger_parser_correction != [] and (
                                ginger_parser_correction_definition_1 == "Error ignore" or ginger_parser_correction_definition_2 == "Error ignore" or ginger_parser_correction_definition_3 == "Error ignore"):
                print(ginger_parser)
                corrected_text = ginger_parser['result']
                if len(ginger_parser['corrections']) == 1:
                    message_with_corrections = "There is a mistake. Did you mean: '" + corrected_text + "'? If not, please type 'no' to ignore this suggestion and continue. Otherwise, please try again."
                else:
                    message_with_corrections = "There are mistakes. Did you mean: '" + corrected_text + "'? If not, please type 'no' to ignore this suggestion and continue. Otherwise, please try again."
                dispatcher.utter_message(message_with_corrections)
                return [
                    UserUtteranceReverted(),
                    SlotSet('last_answered_question', question),
                    SlotSet(general_answer_slot, text),
                ]
            elif ginger_parser_correction == []:
                print('second general question: ')
                print(question)
                dispatcher.utter_message(question)
                return [
                    SlotSet('last_answered_question', question),
                    SlotSet(general_answer_slot, text),
                    # FollowupAction('action_ask_second_random_specialist_question_out_of_four'),
                ]
            else:
                grammar_check = requests.post(grammar_url, grammar_data)
                grammar_check_dic = json.loads(grammar_check.text)
                grammar_check_matches = grammar_check_dic.get('matches')
                if grammar_check_matches == []:
                    print('first specialist question: ')
                    print(question)
                    dispatcher.utter_message(question)
                    return [
                        SlotSet('last_answered_question', question),
                        SlotSet(general_answer_slot, text),
                        # FollowupAction('action_ask_second_random_specialist_question_out_of_four'),
                    ]
                else:
                    messages = []
                    replacements = []
                    mistake_positions = []
                    mistake_lengths = []

                    matches = grammar_check_dic['matches']

                    for check in matches:
                        messages.append(check['message'])
                        try:
                            replacements.append(check['replacements'][0]['value'])
                        except:
                            replacements = []
                        mistake_positions.append(check['offset'])
                        mistake_lengths.append(check['length'])

                    if replacements != []:

                        number_of_mistakes = len(messages)

                        position_list = []

                        text_chunks = []

                        position_list_formatted = []

                        corrected_text = ""

                        corrected_message_intro = ""

                        if len(matches) >= 1:
                            if len(matches) == 1:
                                corrected_message_intro = "There is a mistake. "
                            else:
                                corrected_message_intro = "There are " + str(
                                    number_of_mistakes) + " grammatical mistakes. "

                            for i in range(0, len(mistake_positions)):
                                mistake_end = mistake_positions[i] + mistake_lengths[i]
                                position_list.append(mistake_positions[i])
                                position_list.append(mistake_end)

                            position_list.insert(0, 0)
                            position_list.insert(len(position_list), len(text))

                            for i in range(0, len(position_list), 2):
                                position_list_formatted.append([position_list[i], position_list[i + 1]])

                            for i in range(0, len(position_list_formatted)):
                                text_chunks.append(text[position_list_formatted[i][0]:position_list_formatted[i][1]])

                            for i in range(0, len(replacements)):
                                if i == (len(replacements) - 1):
                                    corrected_text += text_chunks[i] + replacements[i] + text_chunks[i + 1]
                                else:
                                    corrected_text += text_chunks[i] + replacements[i]

                        message_with_corrections = corrected_message_intro + "Did you mean: '" + corrected_text + "'? If not, please type 'no' to ignore this suggestion and continue. Otherwise, please try again."

                        dispatcher.utter_message(message_with_corrections)

                        return [
                            UserUtteranceReverted(),
                            SlotSet('last_answered_question', question),
                            SlotSet(general_answer_slot, text),
                        ]

                    else:
                        dispatcher.utter_message(messages[0])


class SecondRandomSpecialistQuestionOutOfFour(Action):
    def name(self):
        return "action_ask_second_random_specialist_question_out_of_four"

    def run(self, dispatcher: CollectingDispatcher, tracker: Tracker, domain: Dict[Text, Any]) -> List[Dict[Text, Any]]:
        text = tracker.current_state()['latest_message']['text']
        # text = text.replace('/', '')
        text = re.sub(r'(?<=[.,])(?=[^\s])', r' ', text)
        text_len = len(text)
        text = text[0:1].upper() + text[1:text_len]
        grammar_data = "language=en-US&disabledRules=MORFOLOGIK_RULE_EN_US&enabledOnly=false&text=" + text
        grammar_url = "http://localhost:8081/v2/check"
        ginger_parser = parser.parse(text)
        questions = tracker.get_slot('job_specialist_questions')
        question = questions[1]
        text_list = [text]
        profanity = predict_prob(text_list)

        no_string_list = ['no', 'nah', 'nope', 'no way', 'no way!', 'no!', 'nope!']
        if profanity[0] > 0.7:
            dispatcher.utter_message('Please avoid profanities and try again.')
            return [
                UserUtteranceReverted()
            ]
        else:
            ginger_parser_correction = ginger_parser.get('corrections')
            try:
                ginger_parser_correction_definition_1 = ginger_parser_correction[0]['definition']
                if ginger_parser_correction_definition_1 == "Accept space":
                    ginger_parser_correction_definition_1 = "Error ignore"
            except:
                ginger_parser_correction_definition_1 = "not in range"
            try:
                ginger_parser_correction_definition_2 = ginger_parser_correction[1]['definition']
                if ginger_parser_correction_definition_2 == "Accept space":
                    ginger_parser_correction_definition_2 = "Error ignore"
            except:
                ginger_parser_correction_definition_2 = "not in range"
            try:
                ginger_parser_correction_definition_3 = ginger_parser_correction[2]['definition']
                if ginger_parser_correction_definition_3 == "Accept space":
                    ginger_parser_correction_definition_3 = "Error ignore"
            except:
                ginger_parser_correction_definition_3 = "not in range"
            print(ginger_parser_correction_definition_1)
            print(ginger_parser_correction_definition_2)
            print(ginger_parser_correction_definition_3)

            text_lower = text.lower()
            if text_lower in no_string_list:
                dispatcher.utter_message(question)
                return [
                    SlotSet('last_answered_question', question),
                    # FollowupAction('action_ask_third_random_specialist_question_out_of_four'),
                ]
            elif ginger_parser_correction != [] and (
                                ginger_parser_correction_definition_1 == "Error ignore" or ginger_parser_correction_definition_2 == "Error ignore" or ginger_parser_correction_definition_3 == "Error ignore"):
                print(ginger_parser)
                corrected_text = ginger_parser['result']
                if len(ginger_parser['corrections']) == 1:
                    message_with_corrections = "There is a mistake. Did you mean: '" + corrected_text + "'? If not, please type 'no' to ignore this suggestion and continue. Otherwise, please try again."
                else:
                    message_with_corrections = "There are mistakes. Did you mean: '" + corrected_text + "'? If not, please type 'no' to ignore this suggestion and continue. Otherwise, please try again."
                dispatcher.utter_message(message_with_corrections)
                return [
                    UserUtteranceReverted(),
                    SlotSet('job_answer_first_specialist', text),
                    SlotSet('last_answered_question', question),
                ]
            elif ginger_parser_correction == []:
                print('second general question: ')
                print(question)
                dispatcher.utter_message(question)
                return [
                    SlotSet('last_answered_question', question),
                    SlotSet('job_answer_first_specialist', text),
                    # FollowupAction('action_ask_third_random_specialist_question_out_of_four'),
                ]
            else:
                grammar_check = requests.post(grammar_url, grammar_data)
                grammar_check_dic = json.loads(grammar_check.text)
                grammar_check_matches = grammar_check_dic.get('matches')
                if grammar_check_matches == []:
                    print('second specialist question: ')
                    print(question)
                    dispatcher.utter_message(question)
                    return [
                        SlotSet('last_answered_question', question),
                        SlotSet('job_answer_first_specialist', text),
                        # FollowupAction('action_ask_third_random_specialist_question_out_of_four'),
                    ]
                else:
                    messages = []
                    replacements = []
                    mistake_positions = []
                    mistake_lengths = []

                    matches = grammar_check_dic['matches']

                    for check in matches:
                        messages.append(check['message'])
                        try:
                            replacements.append(check['replacements'][0]['value'])
                        except:
                            replacements = []
                        mistake_positions.append(check['offset'])
                        mistake_lengths.append(check['length'])

                    if replacements != []:

                        number_of_mistakes = len(messages)

                        position_list = []

                        text_chunks = []

                        position_list_formatted = []

                        corrected_text = ""

                        corrected_message_intro = ""

                        if len(matches) >= 1:
                            if len(matches) == 1:
                                corrected_message_intro = "There is a  mistake. "
                            else:
                                corrected_message_intro = "There are " + str(
                                    number_of_mistakes) + " grammatical mistakes. "

                            for i in range(0, len(mistake_positions)):
                                mistake_end = mistake_positions[i] + mistake_lengths[i]
                                position_list.append(mistake_positions[i])
                                position_list.append(mistake_end)

                            position_list.insert(0, 0)
                            position_list.insert(len(position_list), len(text))

                            for i in range(0, len(position_list), 2):
                                position_list_formatted.append([position_list[i], position_list[i + 1]])

                            for i in range(0, len(position_list_formatted)):
                                text_chunks.append(text[position_list_formatted[i][0]:position_list_formatted[i][1]])

                            for i in range(0, len(replacements)):
                                if i == (len(replacements) - 1):
                                    corrected_text += text_chunks[i] + replacements[i] + text_chunks[i + 1]
                                else:
                                    corrected_text += text_chunks[i] + replacements[i]

                        message_with_corrections = corrected_message_intro + "Did you mean: '" + corrected_text + "'? If not, please type 'no' to ignore this suggestion and continue. Otherwise, please try again."

                        dispatcher.utter_message(message_with_corrections)

                        return [
                            UserUtteranceReverted(),
                            SlotSet('job_answer_first_specialist', text),
                            SlotSet('last_answered_question', question),
                        ]
                    else:
                        dispatcher.utter_message(messages[0])


class ThirdRandomSpecialistQuestionOutOfFour(Action):
    def name(self):
        return "action_ask_third_random_specialist_question_out_of_four"

    def run(self, dispatcher: CollectingDispatcher, tracker: Tracker, domain: Dict[Text, Any]) -> List[Dict[Text, Any]]:
        text = tracker.current_state()['latest_message']['text']
        # text = text.replace('/', '')
        text = re.sub(r'(?<=[.,])(?=[^\s])', r' ', text)
        text_len = len(text)
        text = text[0:1].upper() + text[1:text_len]
        grammar_data = "language=en-US&disabledRules=MORFOLOGIK_RULE_EN_US&enabledOnly=false&text=" + text
        grammar_url = "http://localhost:8081/v2/check"
        ginger_parser = parser.parse(text)
        questions = tracker.get_slot('job_specialist_questions')
        question = questions[2]

        text_list = [text]
        profanity = predict_prob(text_list)

        no_string_list = ['no', 'nah', 'nope', 'no way', 'no way!', 'no!', 'nope!']
        if profanity[0] > 0.7:
            dispatcher.utter_message('Please avoid profanities and try again.')
            return [
                UserUtteranceReverted(),
            ]
        else:
            ginger_parser_correction = ginger_parser.get('corrections')
            try:
                ginger_parser_correction_definition_1 = ginger_parser_correction[0]['definition']
                if ginger_parser_correction_definition_1 == "Accept space":
                    ginger_parser_correction_definition_1 = "Error ignore"
            except:
                ginger_parser_correction_definition_1 = "not in range"
            try:
                ginger_parser_correction_definition_2 = ginger_parser_correction[1]['definition']
                if ginger_parser_correction_definition_2 == "Accept space":
                    ginger_parser_correction_definition_2 = "Error ignore"
            except:
                ginger_parser_correction_definition_2 = "not in range"
            try:
                ginger_parser_correction_definition_3 = ginger_parser_correction[2]['definition']
                if ginger_parser_correction_definition_3 == "Accept space":
                    ginger_parser_correction_definition_3 = "Error ignore"
            except:
                ginger_parser_correction_definition_3 = "not in range"
            print(ginger_parser_correction_definition_1)
            print(ginger_parser_correction_definition_2)
            print(ginger_parser_correction_definition_3)

            text_lower = text.lower()
            if text_lower in no_string_list:
                dispatcher.utter_message(question)
                return [
                    SlotSet('last_answered_question', question),
                    # FollowupAction('action_ask_fourth_random_specialist_question_out_of_four'),
                ]
            elif ginger_parser_correction != [] and (
                                ginger_parser_correction_definition_1 == "Error ignore" or ginger_parser_correction_definition_2 == "Error ignore" or ginger_parser_correction_definition_3 == "Error ignore"):
                print(ginger_parser)
                corrected_text = ginger_parser['result']
                if len(ginger_parser['corrections']) == 1:
                    message_with_corrections = "There is a mistake. Did you mean: '" + corrected_text + "'? If not, please type 'no' to ignore this suggestion and continue. Otherwise, please try again."
                else:
                    message_with_corrections = "There are mistakes. Did you mean: '" + corrected_text + "'? If not, please type 'no' to ignore this suggestion and continue. Otherwise, please try again."
                dispatcher.utter_message(message_with_corrections)
                return [
                    UserUtteranceReverted(),
                    SlotSet('job_answer_second_specialist', text),
                    SlotSet('last_answered_question', question),
                ]
            elif ginger_parser_correction == []:
                print('second general question: ')
                print(question)
                dispatcher.utter_message(question)
                return [
                    SlotSet('job_answer_second_specialist', text),
                    SlotSet('last_answered_question', question),
                    # FollowupAction('action_ask_fourth_random_specialist_question_out_of_four'),
                ]
            else:
                grammar_check = requests.post(grammar_url, grammar_data)
                grammar_check_dic = json.loads(grammar_check.text)
                grammar_check_matches = grammar_check_dic.get('matches')
                if grammar_check_matches == []:
                    print('second specialist question: ')
                    print(question)
                    dispatcher.utter_message(question)
                    return [
                        SlotSet('job_answer_second_specialist', text),
                        SlotSet('last_answered_question', question),
                        # FollowupAction('action_ask_fourth_random_specialist_question_out_of_four'),
                    ]
                else:
                    messages = []
                    replacements = []
                    mistake_positions = []
                    mistake_lengths = []

                    matches = grammar_check_dic['matches']

                    for check in matches:
                        messages.append(check['message'])
                        try:
                            replacements.append(check['replacements'][0]['value'])
                        except:
                            replacements = []
                        mistake_positions.append(check['offset'])
                        mistake_lengths.append(check['length'])

                    if replacements != []:

                        number_of_mistakes = len(messages)

                        position_list = []

                        text_chunks = []

                        position_list_formatted = []

                        corrected_text = ""

                        corrected_message_intro = ""

                        if len(matches) >= 1:
                            if len(matches) == 1:
                                corrected_message_intro = "There is a  mistake. "
                            else:
                                corrected_message_intro = "There are " + str(
                                    number_of_mistakes) + " grammatical mistakes. "

                            for i in range(0, len(mistake_positions)):
                                mistake_end = mistake_positions[i] + mistake_lengths[i]
                                position_list.append(mistake_positions[i])
                                position_list.append(mistake_end)

                            position_list.insert(0, 0)
                            position_list.insert(len(position_list), len(text))

                            for i in range(0, len(position_list), 2):
                                position_list_formatted.append([position_list[i], position_list[i + 1]])

                            for i in range(0, len(position_list_formatted)):
                                text_chunks.append(text[position_list_formatted[i][0]:position_list_formatted[i][1]])

                            for i in range(0, len(replacements)):
                                if i == (len(replacements) - 1):
                                    corrected_text += text_chunks[i] + replacements[i] + text_chunks[i + 1]
                                else:
                                    corrected_text += text_chunks[i] + replacements[i]

                        message_with_corrections = corrected_message_intro + "Did you mean: '" + corrected_text + "'? If not, please type 'no' to ignore this suggestion and continue. Otherwise, please try again."

                        dispatcher.utter_message(message_with_corrections)

                        return [
                            UserUtteranceReverted(),
                            SlotSet('job_answer_second_specialist', text),
                            SlotSet('last_answered_question', question),
                        ]
                    else:
                        dispatcher.utter_message(messages[0])


class FourthRandomSpecialistQuestionOutOfFour(Action):
    def name(self):
        return "action_ask_fourth_random_specialist_question_out_of_four"

    def run(self, dispatcher: CollectingDispatcher, tracker: Tracker, domain: Dict[Text, Any]) -> List[Dict[Text, Any]]:
        text = tracker.current_state()['latest_message']['text']
        # text = text.replace('/', '')
        text = re.sub(r'(?<=[.,])(?=[^\s])', r' ', text)
        text_len = len(text)
        text = text[0:1].upper() + text[1:text_len]
        grammar_data = "language=en-US&disabledRules=MORFOLOGIK_RULE_EN_US&enabledOnly=false&text=" + text
        grammar_url = "http://localhost:8081/v2/check"
        ginger_parser = parser.parse(text)
        questions = tracker.get_slot('job_specialist_questions')
        question = questions[3]

        text_list = [text]
        profanity = predict_prob(text_list)

        no_string_list = ['no', 'nah', 'nope', 'no way', 'no way!', 'no!', 'nope!']
        if profanity[0] > 0.7:
            dispatcher.utter_message('Please avoid profanities and try again.')
            return [UserUtteranceReverted()]
        else:
            ginger_parser_correction = ginger_parser.get('corrections')
            try:
                ginger_parser_correction_definition_1 = ginger_parser_correction[0]['definition']
                if ginger_parser_correction_definition_1 == "Accept space":
                    ginger_parser_correction_definition_1 = "Error ignore"
            except:
                ginger_parser_correction_definition_1 = "not in range"
            try:
                ginger_parser_correction_definition_2 = ginger_parser_correction[1]['definition']
                if ginger_parser_correction_definition_2 == "Accept space":
                    ginger_parser_correction_definition_2 = "Error ignore"
            except:
                ginger_parser_correction_definition_2 = "not in range"
            try:
                ginger_parser_correction_definition_3 = ginger_parser_correction[2]['definition']
                if ginger_parser_correction_definition_3 == "Accept space":
                    ginger_parser_correction_definition_3 = "Error ignore"
            except:
                ginger_parser_correction_definition_3 = "not in range"
            print(ginger_parser_correction_definition_1)
            print(ginger_parser_correction_definition_2)
            print(ginger_parser_correction_definition_3)
            # grammar_check = requests.post(grammar_url, grammar_data)
            # grammar_check_dic = json.loads(grammar_check.text)
            text_lower = text.lower()
            if text_lower in no_string_list:
                dispatcher.utter_message(question)
                return [
                    SlotSet('last_answered_question', question),
                    # FollowupAction('action_generate_detailed_cover_letter'),
                ]
            elif ginger_parser_correction != [] and (
                                ginger_parser_correction_definition_1 == "Error ignore" or ginger_parser_correction_definition_2 == "Error ignore" or ginger_parser_correction_definition_3 == "Error ignore"):
                print(ginger_parser)
                corrected_text = ginger_parser['result']
                if len(ginger_parser['corrections']) == 1:
                    message_with_corrections = "There is a mistake. Did you mean: '" + corrected_text + "'? If not, please type 'no' to ignore this suggestion and continue. Otherwise, please try again."
                else:
                    message_with_corrections = "There are mistakes. Did you mean: '" + corrected_text + "'? If not, please type 'no' to ignore this suggestion and continue. Otherwise, please try again."
                dispatcher.utter_message(message_with_corrections)
                return [
                    UserUtteranceReverted(),
                    SlotSet('job_answer_third_specialist', text),
                    SlotSet('last_answered_question', question),
                ]
            elif ginger_parser_correction == []:
                print('second general question: ')
                print(question)
                dispatcher.utter_message(question)
                return [
                    SlotSet('job_answer_third_specialist', text),
                    SlotSet('last_answered_question', question),
                    # FollowupAction('action_generate_detailed_cover_letter'),
                ]
            else:
                grammar_check = requests.post(grammar_url, grammar_data)
                grammar_check_dic = json.loads(grammar_check.text)
                grammar_check_matches = grammar_check_dic.get('matches')
                if grammar_check_matches == []:
                    print('second specialist question: ')
                    print(question)
                    dispatcher.utter_message(question)
                    return [
                        SlotSet('job_answer_third_specialist', text),
                        SlotSet('last_answered_question', question),
                        # FollowupAction('action_generate_detailed_cover_letter'),
                    ]
                else:
                    messages = []
                    replacements = []
                    mistake_positions = []
                    mistake_lengths = []

                    matches = grammar_check_dic['matches']

                    for check in matches:
                        messages.append(check['message'])
                        try:
                            replacements.append(check['replacements'][0]['value'])
                        except:
                            replacements = []
                        mistake_positions.append(check['offset'])
                        mistake_lengths.append(check['length'])

                    if replacements != []:

                        number_of_mistakes = len(messages)

                        position_list = []

                        text_chunks = []

                        position_list_formatted = []

                        corrected_text = ""

                        corrected_message_intro = ""

                        if len(matches) >= 1:
                            if len(matches) == 1:
                                corrected_message_intro = "There is a  mistake. "
                            else:
                                corrected_message_intro = "There are " + str(
                                    number_of_mistakes) + " grammatical mistakes. "

                            for i in range(0, len(mistake_positions)):
                                mistake_end = mistake_positions[i] + mistake_lengths[i]
                                position_list.append(mistake_positions[i])
                                position_list.append(mistake_end)

                            position_list.insert(0, 0)
                            position_list.insert(len(position_list), len(text))

                            for i in range(0, len(position_list), 2):
                                position_list_formatted.append([position_list[i], position_list[i + 1]])

                            for i in range(0, len(position_list_formatted)):
                                text_chunks.append(text[position_list_formatted[i][0]:position_list_formatted[i][1]])

                            for i in range(0, len(replacements)):
                                if i == (len(replacements) - 1):
                                    corrected_text += text_chunks[i] + replacements[i] + text_chunks[i + 1]
                                else:
                                    corrected_text += text_chunks[i] + replacements[i]

                        message_with_corrections = corrected_message_intro + "Did you mean: '" + corrected_text + "'? If not, please type 'no' to ignore this suggestion and continue. Otherwise, please try again."

                        dispatcher.utter_message(message_with_corrections)

                        return [
                            UserUtteranceReverted(),
                            SlotSet('job_answer_third_specialist', text),
                            SlotSet('last_answered_question', question),
                        ]
                    else:
                        dispatcher.utter_message(messages[0])


class FirstRandomSpecialistQuestionOutOfThree(Action):
    def name(self):
        return "action_ask_first_random_specialist_question_out_of_three"

    def run(self, dispatcher: CollectingDispatcher, tracker: Tracker, domain: Dict[Text, Any]) -> List[Dict[Text, Any]]:
        text = tracker.current_state()['latest_message']['text']
        # text = text.replace('/', '')
        text = re.sub(r'(?<=[.,])(?=[^\s])', r' ', text)
        text_len = len(text)
        text = text[0:1].upper() + text[1:text_len]
        user_id = (tracker.current_state())["sender_id"]
        ginger_parser = parser.parse(text)
        grammar_data = "language=en-US&disabledRules=MORFOLOGIK_RULE_EN_US&enabledOnly=false&text=" + text
        grammar_url = "http://localhost:8081/v2/check"

        text_questions = tracker.get_slot('text_type_questions')
        list_questions = tracker.get_slot('list_type_questions')
        button_questions = tracker.get_slot('specialist_button_questions_with_ids')
        questions = tracker.get_slot('job_specialist_questions')
        question = questions[0]

        general_questions = tracker.get_slot('job_general_questions')
        last_answered_specialist_question = tracker.get_slot('last_answered_question')

        for question_item in general_questions:
            if last_answered_specialist_question == question_item:
                question_num = general_questions.index(question_item) + 1
                if question_num == 2:
                    general_answer_slot = 'job_answer_second_general'
                    # return SlotSet('job_answer_second_specialist', text)
                elif question_num == 3:
                    general_answer_slot = 'job_answer_third_general'
                    # return SlotSet('job_answer_third_specialist', text)

        print("text questions = ", text_questions)
        print("button questions = ", button_questions)
        print("list_questions", list_questions)

        text_list = [text]
        profanity = predict_prob(text_list)
        no_string_list = ['no', 'nah', 'nope', 'no way', 'no way!', 'no!', 'nope!']

        general_job_answer_slot = ""

        print("DEBUG general_job_answer_slot:")
        print(general_job_answer_slot)

        if profanity[0] > 0.7:
            dispatcher.utter_message('Please avoid profanities and try again.')
            return [UserUtteranceReverted()]
        else:
            ginger_parser_correction = ginger_parser.get('corrections')
            try:
                ginger_parser_correction_definition_1 = ginger_parser_correction[0]['definition']
                if ginger_parser_correction_definition_1 == "Accept space":
                    ginger_parser_correction_definition_1 = "Error ignore"
            except:
                ginger_parser_correction_definition_1 = "not in range"
            try:
                ginger_parser_correction_definition_2 = ginger_parser_correction[1]['definition']
                if ginger_parser_correction_definition_2 == "Accept space":
                    ginger_parser_correction_definition_2 = "Error ignore"
            except:
                ginger_parser_correction_definition_2 = "not in range"
            try:
                ginger_parser_correction_definition_3 = ginger_parser_correction[2]['definition']
                if ginger_parser_correction_definition_3 == "Accept space":
                    ginger_parser_correction_definition_3 = "Error ignore"
            except:
                ginger_parser_correction_definition_3 = "not in range"
            print(ginger_parser_correction_definition_1)
            print(ginger_parser_correction_definition_2)
            print(ginger_parser_correction_definition_3)
            # grammar_check = requests.post(grammar_url, grammar_data)
            # grammar_check_dic = json.loads(grammar_check.text)
            text_lower = text.lower()
            if text_lower in no_string_list:
                dispatcher.utter_message(question)
                return [
                    SlotSet('last_answered_question', question),
                    # FollowupAction('action_ask_second_random_specialist_question_out_of_three'),
                ]
            elif ginger_parser_correction != [] and (
                                ginger_parser_correction_definition_1 == "Error ignore" or ginger_parser_correction_definition_2 == "Error ignore" or ginger_parser_correction_definition_3 == "Error ignore"):
                print(ginger_parser)
                corrected_text = ginger_parser['result']
                if len(ginger_parser['corrections']) == 1:
                    message_with_corrections = "There is a mistake. Did you mean: '" + corrected_text + "'? If not, please type 'no' to ignore this suggestion and continue. Otherwise, please try again."
                else:
                    message_with_corrections = "There are mistakes. Did you mean: '" + corrected_text + "'? If not, please type 'no' to ignore this suggestion and continue. Otherwise, please try again."
                dispatcher.utter_message(message_with_corrections)
                return [
                    UserUtteranceReverted(),
                    SlotSet('last_answered_question', question),
                    SlotSet(general_answer_slot, text),
                ]
            elif ginger_parser_correction == []:
                print('second general question: ')
                print(question)
                dispatcher.utter_message(question)
                return [
                    SlotSet('last_answered_question', question),
                    SlotSet(general_answer_slot, text),
                    # FollowupAction('action_ask_second_random_specialist_question_out_of_three'),
                ]
            else:
                grammar_check = requests.post(grammar_url, grammar_data)
                grammar_check_dic = json.loads(grammar_check.text)
                grammar_check_matches = grammar_check_dic.get('matches')
                if grammar_check_matches == []:
                    print('first specialist question: ')
                    print(question)
                    dispatcher.utter_message(question)
                    return [
                        SlotSet('last_answered_question', question),
                        SlotSet(general_answer_slot, text),
                        # FollowupAction('action_ask_second_random_specialist_question_out_of_three'),
                    ]
                else:
                    messages = []
                    replacements = []
                    mistake_positions = []
                    mistake_lengths = []

                    matches = grammar_check_dic['matches']

                    for check in matches:
                        messages.append(check['message'])
                        try:
                            replacements.append(check['replacements'][0]['value'])
                        except:
                            replacements = []
                        mistake_positions.append(check['offset'])
                        mistake_lengths.append(check['length'])

                    if replacements != []:

                        number_of_mistakes = len(messages)

                        position_list = []

                        text_chunks = []

                        position_list_formatted = []

                        corrected_text = ""

                        corrected_message_intro = ""

                        if len(matches) >= 1:
                            if len(matches) == 1:
                                corrected_message_intro = "There is a mistake. "
                            else:
                                corrected_message_intro = "There are " + str(
                                    number_of_mistakes) + " grammatical mistakes. "

                            for i in range(0, len(mistake_positions)):
                                mistake_end = mistake_positions[i] + mistake_lengths[i]
                                position_list.append(mistake_positions[i])
                                position_list.append(mistake_end)

                            position_list.insert(0, 0)
                            position_list.insert(len(position_list), len(text))

                            for i in range(0, len(position_list), 2):
                                position_list_formatted.append([position_list[i], position_list[i + 1]])

                            for i in range(0, len(position_list_formatted)):
                                text_chunks.append(text[position_list_formatted[i][0]:position_list_formatted[i][1]])

                            for i in range(0, len(replacements)):
                                if i == (len(replacements) - 1):
                                    corrected_text += text_chunks[i] + replacements[i] + text_chunks[i + 1]
                                else:
                                    corrected_text += text_chunks[i] + replacements[i]

                        message_with_corrections = corrected_message_intro + "Did you mean: '" + corrected_text + "'? If not, please type 'no' to ignore this suggestion and continue. Otherwise, please try again."

                        dispatcher.utter_message(message_with_corrections)

                        return [
                            UserUtteranceReverted(),
                            SlotSet('last_answered_question', question),
                            SlotSet(general_answer_slot, text),
                        ]

                    else:
                        dispatcher.utter_message(messages[0])


class SecondRandomSpecialistQuestionOutOfThree(Action):
    def name(self):
        return "action_ask_second_random_specialist_question_out_of_three"

    def run(self, dispatcher: CollectingDispatcher, tracker: Tracker, domain: Dict[Text, Any]) -> List[Dict[Text, Any]]:
        text = tracker.current_state()['latest_message']['text']
        # text = text.replace('/', '')
        text = re.sub(r'(?<=[.,])(?=[^\s])', r' ', text)
        text_len = len(text)
        text = text[0:1].upper() + text[1:text_len]
        grammar_data = "language=en-US&disabledRules=MORFOLOGIK_RULE_EN_US&enabledOnly=false&text=" + text
        grammar_url = "http://localhost:8081/v2/check"
        ginger_parser = parser.parse(text)
        questions = tracker.get_slot('job_specialist_questions')
        question = questions[1]
        text_list = [text]
        profanity = predict_prob(text_list)

        no_string_list = ['no', 'nah', 'nope', 'no way', 'no way!', 'no!', 'nope!']
        if profanity[0] > 0.7:
            dispatcher.utter_message('Please avoid profanities and try again.')
            return [
                UserUtteranceReverted()
            ]
        else:
            ginger_parser_correction = ginger_parser.get('corrections')
            try:
                ginger_parser_correction_definition_1 = ginger_parser_correction[0]['definition']
                if ginger_parser_correction_definition_1 == "Accept space":
                    ginger_parser_correction_definition_1 = "Error ignore"
            except:
                ginger_parser_correction_definition_1 = "not in range"
            try:
                ginger_parser_correction_definition_2 = ginger_parser_correction[1]['definition']
                if ginger_parser_correction_definition_2 == "Accept space":
                    ginger_parser_correction_definition_2 = "Error ignore"
            except:
                ginger_parser_correction_definition_2 = "not in range"
            try:
                ginger_parser_correction_definition_3 = ginger_parser_correction[2]['definition']
                if ginger_parser_correction_definition_3 == "Accept space":
                    ginger_parser_correction_definition_3 = "Error ignore"
            except:
                ginger_parser_correction_definition_3 = "not in range"
            print(ginger_parser_correction_definition_1)
            print(ginger_parser_correction_definition_2)
            print(ginger_parser_correction_definition_3)

            text_lower = text.lower()
            if text_lower in no_string_list:
                dispatcher.utter_message(question)
                return [
                    SlotSet('last_answered_question', question),
                    # FollowupAction('action_ask_third_random_specialist_question_out_of_three'),
                ]
            elif ginger_parser_correction != [] and (
                                ginger_parser_correction_definition_1 == "Error ignore" or ginger_parser_correction_definition_2 == "Error ignore" or ginger_parser_correction_definition_3 == "Error ignore"):
                print(ginger_parser)
                corrected_text = ginger_parser['result']
                if len(ginger_parser['corrections']) == 1:
                    message_with_corrections = "There is a mistake. Did you mean: '" + corrected_text + "'? If not, please type 'no' to ignore this suggestion and continue. Otherwise, please try again."
                else:
                    message_with_corrections = "There are mistakes. Did you mean: '" + corrected_text + "'? If not, please type 'no' to ignore this suggestion and continue. Otherwise, please try again."
                dispatcher.utter_message(message_with_corrections)
                return [
                    UserUtteranceReverted(),
                    SlotSet('job_answer_first_specialist', text),
                    SlotSet('last_answered_question', question),
                ]
            elif ginger_parser_correction == []:
                print('second general question: ')
                print(question)
                dispatcher.utter_message(question)
                return [
                    SlotSet('last_answered_question', question),
                    SlotSet('job_answer_first_specialist', text),
                    # FollowupAction('action_ask_third_random_specialist_question_out_of_three'),
                ]
            else:
                grammar_check = requests.post(grammar_url, grammar_data)
                grammar_check_dic = json.loads(grammar_check.text)
                grammar_check_matches = grammar_check_dic.get('matches')
                if grammar_check_matches == []:
                    print('second specialist question: ')
                    print(question)
                    dispatcher.utter_message(question)
                    return [
                        SlotSet('last_answered_question', question),
                        SlotSet('job_answer_first_specialist', text),
                        # FollowupAction('action_ask_third_random_specialist_question_out_of_three'),
                    ]
                else:
                    messages = []
                    replacements = []
                    mistake_positions = []
                    mistake_lengths = []

                    matches = grammar_check_dic['matches']

                    for check in matches:
                        messages.append(check['message'])
                        try:
                            replacements.append(check['replacements'][0]['value'])
                        except:
                            replacements = []
                        mistake_positions.append(check['offset'])
                        mistake_lengths.append(check['length'])

                    if replacements != []:

                        number_of_mistakes = len(messages)

                        position_list = []

                        text_chunks = []

                        position_list_formatted = []

                        corrected_text = ""

                        corrected_message_intro = ""

                        if len(matches) >= 1:
                            if len(matches) == 1:
                                corrected_message_intro = "There is a  mistake. "
                            else:
                                corrected_message_intro = "There are " + str(
                                    number_of_mistakes) + " grammatical mistakes. "

                            for i in range(0, len(mistake_positions)):
                                mistake_end = mistake_positions[i] + mistake_lengths[i]
                                position_list.append(mistake_positions[i])
                                position_list.append(mistake_end)

                            position_list.insert(0, 0)
                            position_list.insert(len(position_list), len(text))

                            for i in range(0, len(position_list), 2):
                                position_list_formatted.append([position_list[i], position_list[i + 1]])

                            for i in range(0, len(position_list_formatted)):
                                text_chunks.append(text[position_list_formatted[i][0]:position_list_formatted[i][1]])

                            for i in range(0, len(replacements)):
                                if i == (len(replacements) - 1):
                                    corrected_text += text_chunks[i] + replacements[i] + text_chunks[i + 1]
                                else:
                                    corrected_text += text_chunks[i] + replacements[i]

                        message_with_corrections = corrected_message_intro + "Did you mean: '" + corrected_text + "'? If not, please type 'no' to ignore this suggestion and continue. Otherwise, please try again."

                        dispatcher.utter_message(message_with_corrections)

                        return [
                            UserUtteranceReverted(),
                            SlotSet('job_answer_first_specialist', text),
                            SlotSet('last_answered_question', question),
                        ]
                    else:
                        dispatcher.utter_message(messages[0])


class ThirdRandomSpecialistQuestionOutOfThree(Action):
    def name(self):
        return "action_ask_third_random_specialist_question_out_of_three"

    def run(self, dispatcher: CollectingDispatcher, tracker: Tracker, domain: Dict[Text, Any]) -> List[Dict[Text, Any]]:
        text = tracker.current_state()['latest_message']['text']
        # text = text.replace('/', '')
        text = re.sub(r'(?<=[.,])(?=[^\s])', r' ', text)
        text_len = len(text)
        text = text[0:1].upper() + text[1:text_len]
        grammar_data = "language=en-US&disabledRules=MORFOLOGIK_RULE_EN_US&enabledOnly=false&text=" + text
        grammar_url = "http://localhost:8081/v2/check"
        ginger_parser = parser.parse(text)
        questions = tracker.get_slot('job_specialist_questions')
        question = questions[2]

        text_list = [text]
        profanity = predict_prob(text_list)

        no_string_list = ['no', 'nah', 'nope', 'no way', 'no way!', 'no!', 'nope!']
        if profanity[0] > 0.7:
            dispatcher.utter_message('Please avoid profanities and try again.')
            return [
                UserUtteranceReverted(),
            ]
        else:
            ginger_parser_correction = ginger_parser.get('corrections')
            try:
                ginger_parser_correction_definition_1 = ginger_parser_correction[0]['definition']
                if ginger_parser_correction_definition_1 == "Accept space":
                    ginger_parser_correction_definition_1 = "Error ignore"
            except:
                ginger_parser_correction_definition_1 = "not in range"
            try:
                ginger_parser_correction_definition_2 = ginger_parser_correction[1]['definition']
                if ginger_parser_correction_definition_2 == "Accept space":
                    ginger_parser_correction_definition_2 = "Error ignore"
            except:
                ginger_parser_correction_definition_2 = "not in range"
            try:
                ginger_parser_correction_definition_3 = ginger_parser_correction[2]['definition']
                if ginger_parser_correction_definition_3 == "Accept space":
                    ginger_parser_correction_definition_3 = "Error ignore"
            except:
                ginger_parser_correction_definition_3 = "not in range"
            print(ginger_parser_correction_definition_1)
            print(ginger_parser_correction_definition_2)
            print(ginger_parser_correction_definition_3)

            text_lower = text.lower()
            if text_lower in no_string_list:
                dispatcher.utter_message(question)
                return [
                    SlotSet('last_answered_question', question),
                    # FollowupAction('action_generate_detailed_cover_letter'),
                ]
            elif ginger_parser_correction != [] and (
                                ginger_parser_correction_definition_1 == "Error ignore" or ginger_parser_correction_definition_2 == "Error ignore" or ginger_parser_correction_definition_3 == "Error ignore"):
                print(ginger_parser)
                corrected_text = ginger_parser['result']
                if len(ginger_parser['corrections']) == 1:
                    message_with_corrections = "There is a mistake. Did you mean: '" + corrected_text + "'? If not, please type 'no' to ignore this suggestion and continue. Otherwise, please try again."
                else:
                    message_with_corrections = "There are mistakes. Did you mean: '" + corrected_text + "'? If not, please type 'no' to ignore this suggestion and continue. Otherwise, please try again."
                dispatcher.utter_message(message_with_corrections)
                return [
                    UserUtteranceReverted(),
                    SlotSet('job_answer_second_specialist', text),
                    SlotSet('last_answered_question', question),
                ]
            elif ginger_parser_correction == []:
                print('second general question: ')
                print(question)
                dispatcher.utter_message(question)
                return [
                    SlotSet('job_answer_second_specialist', text),
                    SlotSet('last_answered_question', question),
                    # FollowupAction('action_generate_detailed_cover_letter'),
                ]
            else:
                grammar_check = requests.post(grammar_url, grammar_data)
                grammar_check_dic = json.loads(grammar_check.text)
                grammar_check_matches = grammar_check_dic.get('matches')
                if grammar_check_matches == []:
                    print('second specialist question: ')
                    print(question)
                    dispatcher.utter_message(question)
                    return [
                        SlotSet('job_answer_second_specialist', text),
                        SlotSet('last_answered_question', question),
                        # FollowupAction('action_generate_detailed_cover_letter'),
                    ]
                else:
                    messages = []
                    replacements = []
                    mistake_positions = []
                    mistake_lengths = []

                    matches = grammar_check_dic['matches']

                    for check in matches:
                        messages.append(check['message'])
                        try:
                            replacements.append(check['replacements'][0]['value'])
                        except:
                            replacements = []
                        mistake_positions.append(check['offset'])
                        mistake_lengths.append(check['length'])

                    if replacements != []:

                        number_of_mistakes = len(messages)

                        position_list = []

                        text_chunks = []

                        position_list_formatted = []

                        corrected_text = ""

                        corrected_message_intro = ""

                        if len(matches) >= 1:
                            if len(matches) == 1:
                                corrected_message_intro = "There is a  mistake. "
                            else:
                                corrected_message_intro = "There are " + str(
                                    number_of_mistakes) + " grammatical mistakes. "

                            for i in range(0, len(mistake_positions)):
                                mistake_end = mistake_positions[i] + mistake_lengths[i]
                                position_list.append(mistake_positions[i])
                                position_list.append(mistake_end)

                            position_list.insert(0, 0)
                            position_list.insert(len(position_list), len(text))

                            for i in range(0, len(position_list), 2):
                                position_list_formatted.append([position_list[i], position_list[i + 1]])

                            for i in range(0, len(position_list_formatted)):
                                text_chunks.append(text[position_list_formatted[i][0]:position_list_formatted[i][1]])

                            for i in range(0, len(replacements)):
                                if i == (len(replacements) - 1):
                                    corrected_text += text_chunks[i] + replacements[i] + text_chunks[i + 1]
                                else:
                                    corrected_text += text_chunks[i] + replacements[i]

                        message_with_corrections = corrected_message_intro + "Did you mean: '" + corrected_text + "'? If not, please type 'no' to ignore this suggestion and continue. Otherwise, please try again."

                        dispatcher.utter_message(message_with_corrections)

                        return [
                            UserUtteranceReverted(),
                            SlotSet('job_answer_second_specialist', text),
                            SlotSet('last_answered_question', question),
                        ]
                    else:
                        dispatcher.utter_message(messages[0])


class FirstRandomSpecialistQuestionOutOfTwo(Action):
    def name(self):
        return "action_ask_first_random_specialist_question_out_of_two"

    def run(self, dispatcher: CollectingDispatcher, tracker: Tracker, domain: Dict[Text, Any]) -> List[Dict[Text, Any]]:
        text = tracker.current_state()['latest_message']['text']
        # text = text.replace('/', '')
        text = re.sub(r'(?<=[.,])(?=[^\s])', r' ', text)
        text_len = len(text)
        text = text[0:1].upper() + text[1:text_len]
        user_id = (tracker.current_state())["sender_id"]
        ginger_parser = parser.parse(text)
        grammar_data = "language=en-US&disabledRules=MORFOLOGIK_RULE_EN_US&enabledOnly=false&text=" + text
        grammar_url = "http://localhost:8081/v2/check"

        text_questions = tracker.get_slot('text_type_questions')
        list_questions = tracker.get_slot('list_type_questions')
        button_questions = tracker.get_slot('specialist_button_questions_with_ids')
        questions = tracker.get_slot('job_specialist_questions')
        question = questions[0]

        general_questions = tracker.get_slot('job_general_questions')
        last_answered_specialist_question = tracker.get_slot('last_answered_question')

        for question_item in general_questions:
            if last_answered_specialist_question == question_item:
                question_num = general_questions.index(question_item) + 1
                if question_num == 2:
                    general_answer_slot = 'job_answer_second_general'
                    # return SlotSet('job_answer_second_specialist', text)
                elif question_num == 3:
                    general_answer_slot = 'job_answer_third_general'
                    # return SlotSet('job_answer_third_specialist', text)

        print("text questions = ", text_questions)
        print("button questions = ", button_questions)
        print("list_questions", list_questions)

        text_list = [text]
        profanity = predict_prob(text_list)
        no_string_list = ['no', 'nah', 'nope', 'no way', 'no way!', 'no!', 'nope!']

        general_job_answer_slot = ""

        print("DEBUG general_job_answer_slot:")
        print(general_job_answer_slot)

        if profanity[0] > 0.7:
            dispatcher.utter_message('Please avoid profanities and try again.')
            return [UserUtteranceReverted()]
        else:
            ginger_parser_correction = ginger_parser.get('corrections')
            try:
                ginger_parser_correction_definition_1 = ginger_parser_correction[0]['definition']
                if ginger_parser_correction_definition_1 == "Accept space":
                    ginger_parser_correction_definition_1 = "Error ignore"
            except:
                ginger_parser_correction_definition_1 = "not in range"
            try:
                ginger_parser_correction_definition_2 = ginger_parser_correction[1]['definition']
                if ginger_parser_correction_definition_2 == "Accept space":
                    ginger_parser_correction_definition_2 = "Error ignore"
            except:
                ginger_parser_correction_definition_2 = "not in range"
            try:
                ginger_parser_correction_definition_3 = ginger_parser_correction[2]['definition']
                if ginger_parser_correction_definition_3 == "Accept space":
                    ginger_parser_correction_definition_3 = "Error ignore"
            except:
                ginger_parser_correction_definition_3 = "not in range"
            print(ginger_parser_correction_definition_1)
            print(ginger_parser_correction_definition_2)
            print(ginger_parser_correction_definition_3)
            # grammar_check = requests.post(grammar_url, grammar_data)
            # grammar_check_dic = json.loads(grammar_check.text)
            text_lower = text.lower()
            if text_lower in no_string_list:
                dispatcher.utter_message(question)
                return [
                    SlotSet('last_answered_question', question),
                    # FollowupAction('action_ask_second_random_specialist_question_out_of_two'),
                ]
            elif ginger_parser_correction != [] and (
                                ginger_parser_correction_definition_1 == "Error ignore" or ginger_parser_correction_definition_2 == "Error ignore" or ginger_parser_correction_definition_3 == "Error ignore"):
                print(ginger_parser)
                corrected_text = ginger_parser['result']
                if len(ginger_parser['corrections']) == 1:
                    message_with_corrections = "There is a mistake. Did you mean: '" + corrected_text + "'? If not, please type 'no' to ignore this suggestion and continue. Otherwise, please try again."
                else:
                    message_with_corrections = "There are mistakes. Did you mean: '" + corrected_text + "'? If not, please type 'no' to ignore this suggestion and continue. Otherwise, please try again."
                dispatcher.utter_message(message_with_corrections)
                return [
                    UserUtteranceReverted(),
                    SlotSet('last_answered_question', question),
                    SlotSet(general_answer_slot, text),
                ]
            elif ginger_parser_correction == []:
                print('second general question: ')
                print(question)
                dispatcher.utter_message(question)
                return [
                    SlotSet('last_answered_question', question),
                    SlotSet(general_answer_slot, text),
                    # FollowupAction('action_ask_second_random_specialist_question_out_of_two'),
                ]
            else:
                grammar_check = requests.post(grammar_url, grammar_data)
                grammar_check_dic = json.loads(grammar_check.text)
                grammar_check_matches = grammar_check_dic.get('matches')
                if grammar_check_matches == []:
                    print('first specialist question: ')
                    print(question)
                    dispatcher.utter_message(question)
                    return [
                        SlotSet('last_answered_question', question),
                        SlotSet(general_answer_slot, text),
                        # FollowupAction('action_ask_second_random_specialist_question_out_of_two'),
                    ]
                else:
                    messages = []
                    replacements = []
                    mistake_positions = []
                    mistake_lengths = []

                    matches = grammar_check_dic['matches']

                    for check in matches:
                        messages.append(check['message'])
                        try:
                            replacements.append(check['replacements'][0]['value'])
                        except:
                            replacements = []
                        mistake_positions.append(check['offset'])
                        mistake_lengths.append(check['length'])

                    if replacements != []:

                        number_of_mistakes = len(messages)

                        position_list = []

                        text_chunks = []

                        position_list_formatted = []

                        corrected_text = ""

                        corrected_message_intro = ""

                        if len(matches) >= 1:
                            if len(matches) == 1:
                                corrected_message_intro = "There is a mistake. "
                            else:
                                corrected_message_intro = "There are " + str(
                                    number_of_mistakes) + " grammatical mistakes. "

                            for i in range(0, len(mistake_positions)):
                                mistake_end = mistake_positions[i] + mistake_lengths[i]
                                position_list.append(mistake_positions[i])
                                position_list.append(mistake_end)

                            position_list.insert(0, 0)
                            position_list.insert(len(position_list), len(text))

                            for i in range(0, len(position_list), 2):
                                position_list_formatted.append([position_list[i], position_list[i + 1]])

                            for i in range(0, len(position_list_formatted)):
                                text_chunks.append(text[position_list_formatted[i][0]:position_list_formatted[i][1]])

                            for i in range(0, len(replacements)):
                                if i == (len(replacements) - 1):
                                    corrected_text += text_chunks[i] + replacements[i] + text_chunks[i + 1]
                                else:
                                    corrected_text += text_chunks[i] + replacements[i]

                        message_with_corrections = corrected_message_intro + "Did you mean: '" + corrected_text + "'? If not, please type 'no' to ignore this suggestion and continue. Otherwise, please try again."

                        dispatcher.utter_message(message_with_corrections)

                        return [
                            UserUtteranceReverted(),
                            SlotSet('last_answered_question', question),
                            SlotSet(general_answer_slot, text),
                        ]

                    else:
                        dispatcher.utter_message(messages[0])


class SecondRandomSpecialistQuestionOutOfTwo(Action):
    def name(self):
        return "action_ask_second_random_specialist_question_out_of_two"

    def run(self, dispatcher: CollectingDispatcher, tracker: Tracker, domain: Dict[Text, Any]) -> List[Dict[Text, Any]]:
        text = tracker.current_state()['latest_message']['text']
        # text = text.replace('/', '')
        text = re.sub(r'(?<=[.,])(?=[^\s])', r' ', text)
        text_len = len(text)
        text = text[0:1].upper() + text[1:text_len]
        grammar_data = "language=en-US&disabledRules=MORFOLOGIK_RULE_EN_US&enabledOnly=false&text=" + text
        grammar_url = "http://localhost:8081/v2/check"
        ginger_parser = parser.parse(text)
        questions = tracker.get_slot('job_specialist_questions')
        question = questions[1]
        text_list = [text]
        profanity = predict_prob(text_list)

        no_string_list = ['no', 'nah', 'nope', 'no way', 'no way!', 'no!', 'nope!']
        if profanity[0] > 0.7:
            dispatcher.utter_message('Please avoid profanities and try again.')
            return [
                UserUtteranceReverted()
            ]
        else:
            ginger_parser_correction = ginger_parser.get('corrections')
            try:
                ginger_parser_correction_definition_1 = ginger_parser_correction[0]['definition']
                if ginger_parser_correction_definition_1 == "Accept space":
                    ginger_parser_correction_definition_1 = "Error ignore"
            except:
                ginger_parser_correction_definition_1 = "not in range"
            try:
                ginger_parser_correction_definition_2 = ginger_parser_correction[1]['definition']
                if ginger_parser_correction_definition_2 == "Accept space":
                    ginger_parser_correction_definition_2 = "Error ignore"
            except:
                ginger_parser_correction_definition_2 = "not in range"
            try:
                ginger_parser_correction_definition_3 = ginger_parser_correction[2]['definition']
                if ginger_parser_correction_definition_3 == "Accept space":
                    ginger_parser_correction_definition_3 = "Error ignore"
            except:
                ginger_parser_correction_definition_3 = "not in range"
            print(ginger_parser_correction_definition_1)
            print(ginger_parser_correction_definition_2)
            print(ginger_parser_correction_definition_3)

            text_lower = text.lower()
            if text_lower in no_string_list:
                dispatcher.utter_message(question)
                return [
                    SlotSet('last_answered_question', question),
                    # FollowupAction('action_generate_detailed_cover_letter'),
                ]
            elif ginger_parser_correction != [] and (
                                ginger_parser_correction_definition_1 == "Error ignore" or ginger_parser_correction_definition_2 == "Error ignore" or ginger_parser_correction_definition_3 == "Error ignore"):
                print(ginger_parser)
                corrected_text = ginger_parser['result']
                if len(ginger_parser['corrections']) == 1:
                    message_with_corrections = "There is a mistake. Did you mean: '" + corrected_text + "'? If not, please type 'no' to ignore this suggestion and continue. Otherwise, please try again."
                else:
                    message_with_corrections = "There are mistakes. Did you mean: '" + corrected_text + "'? If not, please type 'no' to ignore this suggestion and continue. Otherwise, please try again."
                dispatcher.utter_message(message_with_corrections)
                return [
                    UserUtteranceReverted(),
                    SlotSet('job_answer_first_specialist', text),
                    SlotSet('last_answered_question', question),
                ]
            elif ginger_parser_correction == []:
                print('second general question: ')
                print(question)
                dispatcher.utter_message(question)
                return [
                    SlotSet('last_answered_question', question),
                    SlotSet('job_answer_first_specialist', text),
                    # FollowupAction('action_generate_detailed_cover_letter'),
                ]
            else:
                grammar_check = requests.post(grammar_url, grammar_data)
                grammar_check_dic = json.loads(grammar_check.text)
                grammar_check_matches = grammar_check_dic.get('matches')
                if grammar_check_matches == []:
                    print('second specialist question: ')
                    print(question)
                    dispatcher.utter_message(question)
                    return [
                        SlotSet('last_answered_question', question),
                        SlotSet('job_answer_first_specialist', text),
                        # FollowupAction('action_generate_detailed_cover_letter'),
                    ]
                else:
                    messages = []
                    replacements = []
                    mistake_positions = []
                    mistake_lengths = []

                    matches = grammar_check_dic['matches']

                    for check in matches:
                        messages.append(check['message'])
                        try:
                            replacements.append(check['replacements'][0]['value'])
                        except:
                            replacements = []
                        mistake_positions.append(check['offset'])
                        mistake_lengths.append(check['length'])

                    if replacements != []:

                        number_of_mistakes = len(messages)

                        position_list = []

                        text_chunks = []

                        position_list_formatted = []

                        corrected_text = ""

                        corrected_message_intro = ""

                        if len(matches) >= 1:
                            if len(matches) == 1:
                                corrected_message_intro = "There is a  mistake. "
                            else:
                                corrected_message_intro = "There are " + str(
                                    number_of_mistakes) + " grammatical mistakes. "

                            for i in range(0, len(mistake_positions)):
                                mistake_end = mistake_positions[i] + mistake_lengths[i]
                                position_list.append(mistake_positions[i])
                                position_list.append(mistake_end)

                            position_list.insert(0, 0)
                            position_list.insert(len(position_list), len(text))

                            for i in range(0, len(position_list), 2):
                                position_list_formatted.append([position_list[i], position_list[i + 1]])

                            for i in range(0, len(position_list_formatted)):
                                text_chunks.append(text[position_list_formatted[i][0]:position_list_formatted[i][1]])

                            for i in range(0, len(replacements)):
                                if i == (len(replacements) - 1):
                                    corrected_text += text_chunks[i] + replacements[i] + text_chunks[i + 1]
                                else:
                                    corrected_text += text_chunks[i] + replacements[i]

                        message_with_corrections = corrected_message_intro + "Did you mean: '" + corrected_text + "'? If not, please type 'no' to ignore this suggestion and continue. Otherwise, please try again."

                        dispatcher.utter_message(message_with_corrections)

                        return [
                            UserUtteranceReverted(),
                            SlotSet('job_answer_first_specialist', text),
                            SlotSet('last_answered_question', question),
                        ]
                    else:
                        dispatcher.utter_message(messages[0])


class GenerateDetailedCoverLetter(Action):  # re.sub(u"\u005C", )

    def name(self):
        return "action_generate_detailed_cover_letter"

    def run(self, dispatcher: CollectingDispatcher, tracker: Tracker, domain: Dict[Text, Any]) -> List[Dict[Text, Any]]:
        text = tracker.current_state()['latest_message']['text']
        # text = text.replace('/', '')
        text = re.sub(r'(?<=[.,])(?=[^\s])', r' ', text)
        text_len = len(text)
        text = text[0:1].upper() + text[1:text_len]
        grammar_data = "language=en-US&disabledRules=MORFOLOGIK_RULE_EN_US&enabledOnly=false&text=" + text
        grammar_url = "http://localhost:8081/v2/check"
        ginger_parser = parser.parse(text)
        text_list = [text]
        profanity = predict_prob(text_list)
        no_string_list = ['no', 'nah', 'nope', 'no way', 'no way!', 'no!', 'nope!']

        last_answered_specialist_question = tracker.get_slot('last_answered_question')

        specialist_questions_list = tracker.get_slot('job_specialist_questions')

        for question_item in specialist_questions_list:
            if last_answered_specialist_question == question_item:
                question_num = specialist_questions_list.index(question_item) + 1
                if question_num == 2:
                    specialist_job_answer_slot = 'job_answer_second_specialist'
                    # return SlotSet('job_answer_second_specialist', text)
                elif question_num == 3:
                    specialist_job_answer_slot = 'job_answer_third_specialist'
                    # return SlotSet('job_answer_third_specialist', text)
                elif question_num == 4:
                    specialist_job_answer_slot = 'job_answer_fourth_specialist'
                    # return SlotSet('job_answer_fourth_specialist', text)
                elif question_num == 5:
                    specialist_job_answer_slot = 'job_answer_fifth_specialist'
                    # return SlotSet('job_answer_fifth_specialist', text)

        if profanity[0] > 0.7:
            dispatcher.utter_message('Please avoid profanities and try again.')
            return [UserUtteranceReverted()]
        else:
            ginger_parser_correction = ginger_parser.get('corrections')
            try:
                ginger_parser_correction_definition_1 = ginger_parser_correction[0]['definition']
                if ginger_parser_correction_definition_1 == "Accept space":
                    ginger_parser_correction_definition_1 = "Error ignore"
            except:
                ginger_parser_correction_definition_1 = "not in range"
            try:
                ginger_parser_correction_definition_2 = ginger_parser_correction[1]['definition']
                if ginger_parser_correction_definition_2 == "Accept space":
                    ginger_parser_correction_definition_2 = "Error ignore"
            except:
                ginger_parser_correction_definition_2 = "not in range"
            try:
                ginger_parser_correction_definition_3 = ginger_parser_correction[2]['definition']
                if ginger_parser_correction_definition_3 == "Accept space":
                    ginger_parser_correction_definition_3 = "Error ignore"
            except:
                ginger_parser_correction_definition_3 = "not in range"
            print(ginger_parser_correction_definition_1)
            print(ginger_parser_correction_definition_2)
            print(ginger_parser_correction_definition_3)
            text_lower = text.lower()
            if text_lower in no_string_list:
                user_id = (tracker.current_state())["sender_id"]
                user_id_len = len(user_id)
                user_auth = user_id[36:user_id_len]

                environment, admin, password = check_environment()

                payload = {'username': admin, 'password': password}
                # payload = {'username': 'postgres', 'password': os.environ.get('DB_PASSWORD', 'CHANGE_ME')}
                # payload = {'username': os.environ.get('DB_ADMIN', 'admin'), 'password': os.environ.get('DB_PASSWORD', 'CHANGE_ME')}
                token_url = environment + "/cover-letter-api/api-token-auth/"

                r = requests.post(token_url, data=payload)

                token = r.text
                token = literal_eval(token)
                token = token["token"]
                job_ad = tracker.get_slot('job_ad')

                headers = {'Authorization': 'Token ' + token}
                if job_ad is None:
                    job_ad = ""

                job_title = tracker.get_slot('job')
                job_title_lower = job_title.lower()
                job_title_formatted = job_title_lower.replace(' ', "-")

                reconciled_position = tracker.get_slot('reconciled_job')
                reconciled_position = reconciled_position.lower()

                company = tracker.get_slot('org')

                person = tracker.get_slot('person')

                if person:
                    person = person
                else:
                    dispatcher.utter_template('utter_ask_contact_name_only', tracker)

                if user_auth == "None":
                    user_auth = False
                    resume_data = {}
                else:

                    resume_personal_url = environment + "/resume/personal-api/" + user_auth + "/"
                    resume_experience_url = environment + "/resume/experience-api/" + user_auth + "/"
                    resume_education_url = environment + "/resume/education-api/" + user_auth + "/"
                    resume_reference_url = environment + "/resume/reference-api/" + user_auth + "/"

                    personal_resume_data = requests.get(resume_personal_url, headers=headers)
                    experience_resume_data = requests.get(resume_experience_url, headers=headers)
                    education_resume_data = requests.get(resume_education_url, headers=headers)
                    reference_resume_data = requests.get(resume_reference_url, headers=headers)

                    user_auth = True

                    if personal_resume_data.ok:

                        personal_resume_data = json.loads(personal_resume_data.text)
                        experience_resume_data = json.loads(experience_resume_data.text)
                        education_resume_data = json.loads(education_resume_data.text)
                        reference_resume_data = json.loads(reference_resume_data.text)

                        experience_resume_data_list = []
                        education_resume_data_list = []
                        reference_resume_data_list = []

                        if experience_resume_data != []:
                            print(experience_resume_data)
                            for experience in experience_resume_data:
                                experience_resume_data_list.append(experience)
                        if education_resume_data != []:
                            for education in education_resume_data:
                                education_resume_data_list.append(education)
                        if reference_resume_data != []:
                            for reference in reference_resume_data:
                                reference_resume_data_list.append(reference)
                        if experience_resume_data == [] or education_resume_data == [] or reference_resume_data == []:
                            resume_data = {}
                        else:
                            resume_data = personal_resume_data
                            resume_data['experience'] = experience_resume_data_list
                            resume_data['education'] = education_resume_data_list
                            resume_data['referees'] = reference_resume_data_list
                            print(resume_data)
                    else:
                        resume_data = {}

                general_questions = tracker.get_slot('job_general_questions')
                first_general_qu_answer = tracker.get_slot('job_answer_first_general')
                second_general_qu_answer = tracker.get_slot('job_answer_second_general')
                lead_ins = tracker.get_slot('general_questions_lead_ins')

                if len(general_questions) == 2:

                    answers_to_general_questions = {
                        'q1': {
                            'answer': first_general_qu_answer,
                            'lead_in': lead_ins[0]
                        },
                        'q2': {
                            'answer': second_general_qu_answer,
                            'lead_in': lead_ins[1]
                        }
                    }

                if len(general_questions) == 3:
                    third_general_qu_answer = tracker.get_slot('job_answer_third_general')

                    answers_to_general_questions = {
                        'q1': {
                            'answer': first_general_qu_answer,
                            'lead_in': lead_ins[0]
                        },
                        'q2': {
                            'answer': second_general_qu_answer,
                            'lead_in': lead_ins[1]
                        },
                        'q3': {
                            'answer': third_general_qu_answer,
                            'lead_in': lead_ins[2]
                        }
                    }

                specialist_questions = tracker.get_slot('job_specialist_questions')
                specialist_questions_ids = tracker.get_slot('specialist_questions_ids')
                first_specialist_qu_answer = tracker.get_slot('job_answer_first_specialist')

                if len(specialist_questions) == 2:

                    second_specialist_qu_answer = text

                    answers_to_custom_body_templates = {
                        'response_1': {
                            'id': specialist_questions_ids[0],
                            'user_response': first_specialist_qu_answer
                        },
                        'response_2': {
                            'id': specialist_questions_ids[1],
                            'user_response': second_specialist_qu_answer
                        }
                    }

                elif len(specialist_questions) == 3:
                    second_specialist_qu_answer = tracker.get_slot('job_answer_second_specialist')
                    third_specialist_qu_answer = text

                    answers_to_custom_body_templates = {
                        'response_1': {
                            'id': specialist_questions_ids[0],
                            'user_response': first_specialist_qu_answer
                        },
                        'response_2': {
                            'id': specialist_questions_ids[1],
                            'user_response': second_specialist_qu_answer
                        },
                        'response_3': {
                            'id': specialist_questions_ids[2],
                            'user_response': third_specialist_qu_answer
                        }
                    }

                elif len(specialist_questions) == 4:
                    second_specialist_qu_answer = tracker.get_slot('job_answer_second_specialist')
                    third_specialist_qu_answer = tracker.get_slot('job_answer_third_specialist')
                    fourth_specialist_qu_answer = text

                    answers_to_custom_body_templates = {
                        'response_1': {
                            'id': specialist_questions_ids[0],
                            'user_response': first_specialist_qu_answer
                        },
                        'response_2': {
                            'id': specialist_questions_ids[1],
                            'user_response': second_specialist_qu_answer
                        },
                        'response_3': {
                            'id': specialist_questions_ids[2],
                            'user_response': third_specialist_qu_answer
                        },
                        'response_4': {
                            'id': specialist_questions_ids[3],
                            'user_response': fourth_specialist_qu_answer
                        }
                    }

                elif len(specialist_questions) == 5:
                    second_specialist_qu_answer = tracker.get_slot('job_answer_second_specialist')
                    third_specialist_qu_answer = tracker.get_slot('job_answer_third_specialist')
                    fourth_specialist_qu_answer = tracker.get_slot('job_answer_fourth_specialist')
                    fifth_specialist_qu_answer = text

                    answers_to_custom_body_templates = {
                        'response_1': {
                            'id': specialist_questions_ids[0],
                            'user_response': first_specialist_qu_answer
                        },
                        'response_2': {
                            'id': specialist_questions_ids[1],
                            'user_response': second_specialist_qu_answer
                        },
                        'response_3': {
                            'id': specialist_questions_ids[2],
                            'user_response': third_specialist_qu_answer
                        },
                        'response_4': {
                            'id': specialist_questions_ids[3],
                            'user_response': fourth_specialist_qu_answer
                        },
                        'response_5': {
                            'id': specialist_questions_ids[4],
                            'user_response': fifth_specialist_qu_answer
                        }
                    }

                raw_position = job_title_formatted

                position_industry = cover_letter.get_job_industry(reconciled_position)
                position_sub_industry = cover_letter.get_job_sub_industry(reconciled_position)

                print("DEBUG 5.7 2")
                print("Values passed in for basic coverletter:")
                print("===================================")
                print("company: ", company)
                print("position_title:", reconciled_position)
                print("raw_position", raw_position)
                print("position_ad", job_ad)
                print("contact", person)
                print("position_industry", position_industry)
                print("position_sub_industry", position_sub_industry)
                print("user_id_diagnostics", user_id)
                print("resume", resume_data)
                print("answers_to_general_questions", answers_to_general_questions)
                print("answers_to_custom_body_templates", answers_to_custom_body_templates)
                print("===================================")
                print("-")

                try:

                    template, pdf_template_components, diagnostic_report_output_personalised = cover_letter.write_cover_letter(
                        company_raw=company,  # Entity extracted from chat passed from Rasa
                        position_title=reconciled_position,  # Entity extracted from chat passed from Rasa
                        raw_position=raw_position,
                        position_ad=job_ad,  # Entity extracted from chat passed from Rasa
                        contact=person,  # Entity extracted from chat passed from Rasa
                        position_industry=position_industry,
                        # Done through API in Rasa Custom Actions after reconciling position- related industry
                        position_sub_industry=position_sub_industry,
                        # Done through API in Rasa Custom Actions after reconciling position- related sub ind
                        user_id_diagnostics=user_id,
                        resume=resume_data,  # Done through API in Rasa Custom Actions
                        answers_to_general_questions=answers_to_general_questions,
                        # For personalizing resume cover letter later, emtpy dic initiallya
                        answers_to_custom_body_templates=answers_to_custom_body_templates
                        # For personalizing resume cover letter later, emtpy dic initially
                    )

                    data = {
                        "sender": user_id,
                        "data": template
                    }

                    components = json.dumps(pdf_template_components)

                    detailed_data = {
                        "sender": user_id,
                        "data": components
                    }

                    post_full_cover_letter_url = environment + "/cover-letter-api/create-full-cover-letter/"
                    original_cover_letter_url = environment + "/cover-letter-api/create-original-cover-letter/"

                    requests.post(post_full_cover_letter_url, headers=headers, data=data)

                    requests.post(original_cover_letter_url, headers=headers, data=detailed_data)

                    cover_letter_pdf_url = pdf_cover_letter(pdf_template_components,
                                                            user_id)  # TODO: change version to accept string uuid
                    resume_pdf_url = default_template_resume_pdf(resume_data, job_title, position_industry,
                                                                 user_id)  # TODO: change version to accept string uuid resume, position, industry, version

                    dispatcher.utter_message(
                        "I've created your cover letter :). Please visit your dashboard to make changes to or download your cover letter and resume. Here's the link to it: " + cover_letter_pdf_url)

                    return [
                        SlotSet('full_cover_letter', template),
                        SlotSet('cover_letter_url', cover_letter_pdf_url),
                        SlotSet('resume_url', resume_pdf_url),
                        SlotSet(specialist_job_answer_slot, text)
                    ]

                except:

                    dispatcher.utter_message('Sorry, something went wrong. Please try again.')

                    return []
            elif ginger_parser_correction != [] and (
                        ginger_parser_correction_definition_1 == "Error ignore" or ginger_parser_correction_definition_2 == "Error ignore" or ginger_parser_correction_definition_3 == "Error ignore"):
                corrected_text = ginger_parser['result']
                if len(ginger_parser['corrections']) == 1:
                    message_with_corrections = "There is a mistake. Did you mean: '" + corrected_text + "'? If not, please type 'no' to ignore this suggestion and continue. Otherwise, please try again."
                else:
                    message_with_corrections = "There are mistakes. Did you mean: '" + corrected_text + "'? If not, please type 'no' to ignore this suggestion and continue. Otherwise, please try again."
                dispatcher.utter_message(message_with_corrections)
                return [
                    UserUtteranceReverted(),
                    SlotSet(specialist_job_answer_slot, text)
                ]
            elif ginger_parser_correction == []:
                user_id = (tracker.current_state())["sender_id"]
                user_id_len = len(user_id)
                user_auth = user_id[36:user_id_len]

                environment, admin, password = check_environment()

                payload = {'username': admin, 'password': password}
                # payload = {'username': 'postgres', 'password': os.environ.get('DB_PASSWORD', 'CHANGE_ME')}
                # payload = {'username': os.environ.get('DB_ADMIN', 'admin'), 'password': os.environ.get('DB_PASSWORD', 'CHANGE_ME')}
                token_url = environment + "/cover-letter-api/api-token-auth/"

                r = requests.post(token_url, data=payload)

                token = r.text
                token = literal_eval(token)
                token = token["token"]
                job_ad = tracker.get_slot('job_ad')

                headers = {'Authorization': 'Token ' + token}
                if job_ad is None:
                    job_ad = ""

                job_title = tracker.get_slot('job')
                job_title_lower = job_title.lower()
                job_title_formatted = job_title_lower.replace(' ', "-")

                reconciled_position = tracker.get_slot('reconciled_job')
                reconciled_position = reconciled_position.lower()

                company = tracker.get_slot('org')

                person = tracker.get_slot('person')

                if person:
                    person = person
                else:
                    dispatcher.utter_template('utter_ask_contact_name_only', tracker)

                if user_auth == "None":
                    user_auth = False
                    resume_data = {}
                else:

                    resume_personal_url = environment + "/resume/personal-api/" + user_auth + "/"
                    resume_experience_url = environment + "/resume/experience-api/" + user_auth + "/"
                    resume_education_url = environment + "/resume/education-api/" + user_auth + "/"
                    resume_reference_url = environment + "/resume/reference-api/" + user_auth + "/"

                    personal_resume_data = requests.get(resume_personal_url, headers=headers)
                    experience_resume_data = requests.get(resume_experience_url, headers=headers)
                    education_resume_data = requests.get(resume_education_url, headers=headers)
                    reference_resume_data = requests.get(resume_reference_url, headers=headers)

                    user_auth = True

                    if personal_resume_data.ok:

                        personal_resume_data = json.loads(personal_resume_data.text)
                        experience_resume_data = json.loads(experience_resume_data.text)
                        education_resume_data = json.loads(education_resume_data.text)
                        reference_resume_data = json.loads(reference_resume_data.text)

                        experience_resume_data_list = []
                        education_resume_data_list = []
                        reference_resume_data_list = []

                        if experience_resume_data != []:
                            print(experience_resume_data)
                            for experience in experience_resume_data:
                                experience_resume_data_list.append(experience)
                        if education_resume_data != []:
                            for education in education_resume_data:
                                education_resume_data_list.append(education)
                        if reference_resume_data != []:
                            for reference in reference_resume_data:
                                reference_resume_data_list.append(reference)
                        if experience_resume_data == [] or education_resume_data == [] or reference_resume_data == []:
                            resume_data = {}
                        else:
                            resume_data = personal_resume_data
                            resume_data['experience'] = experience_resume_data_list
                            resume_data['education'] = education_resume_data_list
                            resume_data['referees'] = reference_resume_data_list
                            print(resume_data)
                    else:
                        resume_data = {}

                general_questions = tracker.get_slot('job_general_questions')
                first_general_qu_answer = tracker.get_slot('job_answer_first_general')
                second_general_qu_answer = tracker.get_slot('job_answer_second_general')
                lead_ins = tracker.get_slot('general_questions_lead_ins')

                if len(general_questions) == 2:

                    answers_to_general_questions = {
                        'q1': {
                            'answer': first_general_qu_answer,
                            'lead_in': lead_ins[0]
                        },
                        'q2': {
                            'answer': second_general_qu_answer,
                            'lead_in': lead_ins[1]
                        }
                    }

                if len(general_questions) == 3:
                    third_general_qu_answer = tracker.get_slot('job_answer_third_general')

                    answers_to_general_questions = {
                        'q1': {
                            'answer': first_general_qu_answer,
                            'lead_in': lead_ins[0]
                        },
                        'q2': {
                            'answer': second_general_qu_answer,
                            'lead_in': lead_ins[1]
                        },
                        'q3': {
                            'answer': third_general_qu_answer,
                            'lead_in': lead_ins[2]
                        }
                    }

                specialist_questions = tracker.get_slot('job_specialist_questions')
                specialist_questions_ids = tracker.get_slot('specialist_questions_ids')
                first_specialist_qu_answer = tracker.get_slot('job_answer_first_specialist')


                if len(specialist_questions) == 2:

                    second_specialist_qu_answer = text

                    answers_to_custom_body_templates = {
                        'response_1': {
                            'id': specialist_questions_ids[0],
                            'user_response': first_specialist_qu_answer
                        },
                        'response_2': {
                            'id': specialist_questions_ids[1],
                            'user_response': second_specialist_qu_answer
                        }
                    }

                elif len(specialist_questions) == 3:
                    second_specialist_qu_answer = tracker.get_slot('job_answer_second_specialist')
                    third_specialist_qu_answer = text

                    answers_to_custom_body_templates = {
                        'response_1': {
                            'id': specialist_questions_ids[0],
                            'user_response': first_specialist_qu_answer
                        },
                        'response_2': {
                            'id': specialist_questions_ids[1],
                            'user_response': second_specialist_qu_answer
                        },
                        'response_3': {
                            'id': specialist_questions_ids[2],
                            'user_response': third_specialist_qu_answer
                        }
                    }

                elif len(specialist_questions) == 4:
                    second_specialist_qu_answer = tracker.get_slot('job_answer_second_specialist')
                    third_specialist_qu_answer = tracker.get_slot('job_answer_third_specialist')
                    fourth_specialist_qu_answer = text

                    answers_to_custom_body_templates = {
                        'response_1': {
                            'id': specialist_questions_ids[0],
                            'user_response': first_specialist_qu_answer
                        },
                        'response_2': {
                            'id': specialist_questions_ids[1],
                            'user_response': second_specialist_qu_answer
                        },
                        'response_3': {
                            'id': specialist_questions_ids[2],
                            'user_response': third_specialist_qu_answer
                        },
                        'response_4': {
                            'id': specialist_questions_ids[3],
                            'user_response': fourth_specialist_qu_answer
                        }
                    }

                elif len(specialist_questions) == 5:
                    second_specialist_qu_answer = tracker.get_slot('job_answer_second_specialist')
                    third_specialist_qu_answer = tracker.get_slot('job_answer_third_specialist')
                    fourth_specialist_qu_answer = tracker.get_slot('job_answer_fourth_specialist')
                    fifth_specialist_qu_answer = text

                    answers_to_custom_body_templates = {
                        'response_1': {
                            'id': specialist_questions_ids[0],
                            'user_response': first_specialist_qu_answer
                        },
                        'response_2': {
                            'id': specialist_questions_ids[1],
                            'user_response': second_specialist_qu_answer
                        },
                        'response_3': {
                            'id': specialist_questions_ids[2],
                            'user_response': third_specialist_qu_answer
                        },
                        'response_4': {
                            'id': specialist_questions_ids[3],
                            'user_response': fourth_specialist_qu_answer
                        },
                        'response_5': {
                            'id': specialist_questions_ids[4],
                            'user_response': fifth_specialist_qu_answer
                        }
                    }

                raw_position = job_title_formatted

                position_industry = cover_letter.get_job_industry(reconciled_position)
                position_sub_industry = cover_letter.get_job_sub_industry(reconciled_position)

                print("DEBUG 5.7 2")
                print("Values passed in for basic coverletter:")
                print("===================================")
                print("company: ", company)
                print("position_title:", reconciled_position)
                print("raw_position", raw_position)
                print("position_ad", job_ad)
                print("contact", person)
                print("position_industry", position_industry)
                print("position_sub_industry", position_sub_industry)
                print("user_id_diagnostics", user_id)
                print("resume", resume_data)
                print("answers_to_general_questions", answers_to_general_questions)
                print("answers_to_custom_body_templates", answers_to_custom_body_templates)
                print("===================================")
                print("-")

                try:

                    template, pdf_template_components, diagnostic_report_output_personalised = cover_letter.write_cover_letter(
                        company_raw=company,  # Entity extracted from chat passed from Rasa
                        position_title=reconciled_position,  # Entity extracted from chat passed from Rasa
                        raw_position=raw_position,
                        position_ad=job_ad,  # Entity extracted from chat passed from Rasa
                        contact=person,  # Entity extracted from chat passed from Rasa
                        position_industry=position_industry,
                        # Done through API in Rasa Custom Actions after reconciling position- related industry
                        position_sub_industry=position_sub_industry,
                        # Done through API in Rasa Custom Actions after reconciling position- related sub ind
                        user_id_diagnostics=user_id,
                        resume=resume_data,  # Done through API in Rasa Custom Actions
                        answers_to_general_questions=answers_to_general_questions,
                        # For personalizing resume cover letter later, emtpy dic initiallya
                        answers_to_custom_body_templates=answers_to_custom_body_templates
                        # For personalizing resume cover letter later, emtpy dic initially
                    )

                    data = {
                        "sender": user_id,
                        "data": template
                    }

                    components = json.dumps(pdf_template_components)

                    detailed_data = {
                        "sender": user_id,
                        "data": components
                    }

                    post_full_cover_letter_url = environment + "/cover-letter-api/create-full-cover-letter/"
                    original_cover_letter_url = environment + "/cover-letter-api/create-original-cover-letter/"

                    requests.post(post_full_cover_letter_url, headers=headers, data=data)

                    requests.post(original_cover_letter_url, headers=headers, data=detailed_data)

                    cover_letter_pdf_url = pdf_cover_letter(pdf_template_components,
                                                            user_id)  # TODO: change version to accept string uuid
                    resume_pdf_url = default_template_resume_pdf(resume_data, job_title, position_industry,
                                                                 user_id)  # TODO: change version to accept string uuid resume, position, industry, version

                    dispatcher.utter_message(
                        "I've created your cover letter :). Please visit your dashboard to make changes to or download your cover letter and resume. Here's the link to it: " + cover_letter_pdf_url)

                    return [
                        SlotSet('full_cover_letter', template),
                        SlotSet('cover_letter_url', cover_letter_pdf_url),
                        SlotSet('resume_url', resume_pdf_url),
                        SlotSet(specialist_job_answer_slot, text)
                    ]

                except:

                    dispatcher.utter_message('Sorry, something went wrong. Please try again.')

                    return []
            else:
                grammar_check = requests.post(grammar_url, grammar_data)
                grammar_check_dic = json.loads(grammar_check.text)
                grammar_check_matches = grammar_check_dic.get('matches')
                if grammar_check_matches == []:
                    user_id = (tracker.current_state())["sender_id"]
                    user_id_len = len(user_id)
                    user_auth = user_id[36:user_id_len]

                    environment, admin, password = check_environment()

                    payload = {'username': admin, 'password': password}
                    # payload = {'username': 'postgres', 'password': os.environ.get('DB_PASSWORD', 'CHANGE_ME')}
                    # payload = {'username': os.environ.get('DB_ADMIN', 'admin'), 'password': os.environ.get('DB_PASSWORD', 'CHANGE_ME')}
                    token_url = environment + "/cover-letter-api/api-token-auth/"

                    r = requests.post(token_url, data=payload)

                    token = r.text
                    token = literal_eval(token)
                    token = token["token"]
                    job_ad = tracker.get_slot('job_ad')

                    headers = {'Authorization': 'Token ' + token}
                    if job_ad is None:
                        job_ad = ""

                    job_title = tracker.get_slot('job')
                    job_title_lower = job_title.lower()
                    job_title_formatted = job_title_lower.replace(' ', "-")

                    reconciled_position = tracker.get_slot('reconciled_job')
                    reconciled_position = reconciled_position.lower()

                    company = tracker.get_slot('org')

                    person = tracker.get_slot('person')

                    if person:
                        person = person
                    else:
                        dispatcher.utter_template('utter_ask_contact_name_only', tracker)

                    if user_auth == "None":
                        user_auth = False
                        resume_data = {}
                    else:

                        resume_personal_url = environment + "/resume/personal-api/" + user_auth + "/"
                        resume_experience_url = environment + "/resume/experience-api/" + user_auth + "/"
                        resume_education_url = environment + "/resume/education-api/" + user_auth + "/"
                        resume_reference_url = environment + "/resume/reference-api/" + user_auth + "/"

                        personal_resume_data = requests.get(resume_personal_url, headers=headers)
                        experience_resume_data = requests.get(resume_experience_url, headers=headers)
                        education_resume_data = requests.get(resume_education_url, headers=headers)
                        reference_resume_data = requests.get(resume_reference_url, headers=headers)

                        user_auth = True

                        if personal_resume_data.ok:

                            personal_resume_data = json.loads(personal_resume_data.text)
                            experience_resume_data = json.loads(experience_resume_data.text)
                            education_resume_data = json.loads(education_resume_data.text)
                            reference_resume_data = json.loads(reference_resume_data.text)

                            experience_resume_data_list = []
                            education_resume_data_list = []
                            reference_resume_data_list = []

                            if experience_resume_data != []:
                                print(experience_resume_data)
                                for experience in experience_resume_data:
                                    experience_resume_data_list.append(experience)
                            if education_resume_data != []:
                                for education in education_resume_data:
                                    education_resume_data_list.append(education)
                            if reference_resume_data != []:
                                for reference in reference_resume_data:
                                    reference_resume_data_list.append(reference)
                            if experience_resume_data == [] or education_resume_data == [] or reference_resume_data == []:
                                resume_data = {}
                            else:
                                resume_data = personal_resume_data
                                resume_data['experience'] = experience_resume_data_list
                                resume_data['education'] = education_resume_data_list
                                resume_data['referees'] = reference_resume_data_list
                                print(resume_data)
                        else:
                            resume_data = {}

                    general_questions = tracker.get_slot('job_general_questions')
                    first_general_qu_answer = tracker.get_slot('job_answer_first_general')
                    second_general_qu_answer = tracker.get_slot('job_answer_second_general')
                    lead_ins = tracker.get_slot('general_questions_lead_ins')

                    if len(general_questions) == 2:

                        answers_to_general_questions = {
                            'q1': {
                                'answer': first_general_qu_answer,
                                'lead_in': lead_ins[0]
                            },
                            'q2': {
                                'answer': second_general_qu_answer,
                                'lead_in': lead_ins[1]
                            }
                        }

                    if len(general_questions) == 3:
                        third_general_qu_answer = tracker.get_slot('job_answer_third_general')

                        answers_to_general_questions = {
                            'q1': {
                                'answer': first_general_qu_answer,
                                'lead_in': lead_ins[0]
                            },
                            'q2': {
                                'answer': second_general_qu_answer,
                                'lead_in': lead_ins[1]
                            },
                            'q3': {
                                'answer': third_general_qu_answer,
                                'lead_in': lead_ins[2]
                            }
                        }

                    specialist_questions = tracker.get_slot('job_specialist_questions')
                    specialist_questions_ids = tracker.get_slot('specialist_questions_ids')
                    first_specialist_qu_answer = tracker.get_slot('job_answer_first_specialist')

                    if len(specialist_questions) == 2:

                        second_specialist_qu_answer = text

                        answers_to_custom_body_templates = {
                            'response_1': {
                                'id': specialist_questions_ids[0],
                                'user_response': first_specialist_qu_answer
                            },
                            'response_2': {
                                'id': specialist_questions_ids[1],
                                'user_response': second_specialist_qu_answer
                            }
                        }

                    elif len(specialist_questions) == 3:
                        second_specialist_qu_answer = tracker.get_slot('job_answer_second_specialist')
                        third_specialist_qu_answer = text

                        answers_to_custom_body_templates = {
                            'response_1': {
                                'id': specialist_questions_ids[0],
                                'user_response': first_specialist_qu_answer
                            },
                            'response_2': {
                                'id': specialist_questions_ids[1],
                                'user_response': second_specialist_qu_answer
                            },
                            'response_3': {
                                'id': specialist_questions_ids[2],
                                'user_response': third_specialist_qu_answer
                            }
                        }

                    elif len(specialist_questions) == 4:
                        second_specialist_qu_answer = tracker.get_slot('job_answer_second_specialist')
                        third_specialist_qu_answer = tracker.get_slot('job_answer_third_specialist')
                        fourth_specialist_qu_answer = text

                        answers_to_custom_body_templates = {
                            'response_1': {
                                'id': specialist_questions_ids[0],
                                'user_response': first_specialist_qu_answer
                            },
                            'response_2': {
                                'id': specialist_questions_ids[1],
                                'user_response': second_specialist_qu_answer
                            },
                            'response_3': {
                                'id': specialist_questions_ids[2],
                                'user_response': third_specialist_qu_answer
                            },
                            'response_4': {
                                'id': specialist_questions_ids[3],
                                'user_response': fourth_specialist_qu_answer
                            }
                        }

                    elif len(specialist_questions) == 5:
                        second_specialist_qu_answer = tracker.get_slot('job_answer_second_specialist')
                        third_specialist_qu_answer = tracker.get_slot('job_answer_third_specialist')
                        fourth_specialist_qu_answer = tracker.get_slot('job_answer_fourth_specialist')
                        fifth_specialist_qu_answer = text

                        answers_to_custom_body_templates = {
                            'response_1': {
                                'id': specialist_questions_ids[0],
                                'user_response': first_specialist_qu_answer
                            },
                            'response_2': {
                                'id': specialist_questions_ids[1],
                                'user_response': second_specialist_qu_answer
                            },
                            'response_3': {
                                'id': specialist_questions_ids[2],
                                'user_response': third_specialist_qu_answer
                            },
                            'response_4': {
                                'id': specialist_questions_ids[3],
                                'user_response': fourth_specialist_qu_answer
                            },
                            'response_5': {
                                'id': specialist_questions_ids[4],
                                'user_response': fifth_specialist_qu_answer
                            }
                        }

                    raw_position = job_title_formatted

                    position_industry = cover_letter.get_job_industry(reconciled_position)
                    position_sub_industry = cover_letter.get_job_sub_industry(reconciled_position)

                    print("DEBUG 5.7 2")
                    print("Values passed in for basic coverletter:")
                    print("===================================")
                    print("company: ", company)
                    print("position_title:", reconciled_position)
                    print("raw_position", raw_position)
                    print("position_ad", job_ad)
                    print("contact", person)
                    print("position_industry", position_industry)
                    print("position_sub_industry", position_sub_industry)
                    print("user_id_diagnostics", user_id)
                    print("resume", resume_data)
                    print("answers_to_general_questions", answers_to_general_questions)
                    print("answers_to_custom_body_templates", answers_to_custom_body_templates)
                    print("===================================")
                    print("-")

                    try:

                        template, pdf_template_components, diagnostic_report_output_personalised = cover_letter.write_cover_letter(
                            company_raw=company,  # Entity extracted from chat passed from Rasa
                            position_title=reconciled_position,  # Entity extracted from chat passed from Rasa
                            raw_position=raw_position,
                            position_ad=job_ad,  # Entity extracted from chat passed from Rasa
                            contact=person,  # Entity extracted from chat passed from Rasa
                            position_industry=position_industry,
                            # Done through API in Rasa Custom Actions after reconciling position- related industry
                            position_sub_industry=position_sub_industry,
                            # Done through API in Rasa Custom Actions after reconciling position- related sub ind
                            user_id_diagnostics=user_id,
                            resume=resume_data,  # Done through API in Rasa Custom Actions
                            answers_to_general_questions=answers_to_general_questions,
                            # For personalizing resume cover letter later, emtpy dic initiallya
                            answers_to_custom_body_templates=answers_to_custom_body_templates
                            # For personalizing resume cover letter later, emtpy dic initially
                        )

                        data = {
                            "sender": user_id,
                            "data": template
                        }

                        components = json.dumps(pdf_template_components)

                        detailed_data = {
                            "sender": user_id,
                            "data": components
                        }

                        post_full_cover_letter_url = environment + "/cover-letter-api/create-full-cover-letter/"
                        original_cover_letter_url = environment + "/cover-letter-api/create-original-cover-letter/"

                        requests.post(post_full_cover_letter_url, headers=headers, data=data)

                        requests.post(original_cover_letter_url, headers=headers, data=detailed_data)

                        cover_letter_pdf_url = pdf_cover_letter(pdf_template_components,
                                                                user_id)  # TODO: change version to accept string uuid
                        resume_pdf_url = default_template_resume_pdf(resume_data, job_title, position_industry,
                                                                     user_id)  # TODO: change version to accept string uuid resume, position, industry, version

                        dispatcher.utter_message(
                            "I've created your cover letter :). Please visit your dashboard to make changes to or download your cover letter and resume. Here's the link to it: " + cover_letter_pdf_url)

                        return [
                            SlotSet('full_cover_letter', template),
                            SlotSet('cover_letter_url', cover_letter_pdf_url),
                            SlotSet('resume_url', resume_pdf_url),
                            SlotSet(specialist_job_answer_slot, text)
                        ]

                    except:

                        dispatcher.utter_message('Sorry, something went wrong. Please try again.')

                        return []
                else:
                    messages = []
                    replacements = []
                    mistake_positions = []
                    mistake_lengths = []

                    matches = grammar_check_dic['matches']

                    for check in matches:
                        messages.append(check['message'])
                        try:
                            replacements.append(check['replacements'][0]['value'])
                        except:
                            replacements = []
                        mistake_positions.append(check['offset'])
                        mistake_lengths.append(check['length'])

                    if replacements != []:

                        number_of_mistakes = len(messages)

                        position_list = []

                        text_chunks = []

                        position_list_formatted = []

                        corrected_text = ""

                        corrected_message_intro = ""

                        if len(matches) >= 1:
                            if len(matches) == 1:
                                corrected_message_intro = "There is a mistake. "
                            else:
                                corrected_message_intro = "There are " + str(
                                    number_of_mistakes) + " grammatical mistakes. "

                            for i in range(0, len(mistake_positions)):
                                mistake_end = mistake_positions[i] + mistake_lengths[i]
                                position_list.append(mistake_positions[i])
                                position_list.append(mistake_end)

                            position_list.insert(0, 0)
                            position_list.insert(len(position_list), len(text))

                            for i in range(0, len(position_list), 2):
                                position_list_formatted.append([position_list[i], position_list[i + 1]])

                            for i in range(0, len(position_list_formatted)):
                                text_chunks.append(text[position_list_formatted[i][0]:position_list_formatted[i][1]])

                            for i in range(0, len(replacements)):
                                if i == (len(replacements) - 1):
                                    corrected_text += text_chunks[i] + replacements[i] + text_chunks[i + 1]
                                else:
                                    corrected_text += text_chunks[i] + replacements[i]

                        message_with_corrections = corrected_message_intro + "Did you mean: '" + corrected_text + "'? If not, please type 'no' to ignore this suggestion and continue. Otherwise, please try again."

                        dispatcher.utter_message(message_with_corrections)

                        return [
                            UserUtteranceReverted(),
                            SlotSet(specialist_job_answer_slot, text)
                        ]
                    else:
                        dispatcher.utter_message(messages[0])
