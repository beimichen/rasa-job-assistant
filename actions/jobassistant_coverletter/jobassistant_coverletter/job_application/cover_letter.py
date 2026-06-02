# coding=utf-8
"""

JobAssistant Cover Letter Generation

"""

import logging, sys
from pprint import pprint

from slugify import slugify
import random
import gender_guesser.detector as gender
import json
from eventregistry import *
import string

from jobassistant_coverletter.jobassistant_coverletter.job_application.cover_letter_diagnostic_report_generator import \
    create_report_instance
from jobassistant_coverletter.jobassistant_coverletter.job_application.file_path_settings import debug_filenames, \
    local_position_fname, prod_position_fname, local_industries_fname, prod_industries_fname
from jobassistant_coverletter.jobassistant_coverletter.job_application.generic_templates import outro_sentences, \
    conclusion_sentences, sign_offs, recruitment_titles, intro_plug_sentences, education_sentences_one_degree, \
    education_sentences_two_degrees, experience_sentences, selected_accomplishments_dot_points_sentences
from jobassistant_coverletter.jobassistant_coverletter.job_application.job_application_settings import NUMBER_OF_PARAGRAPHS
from jobassistant_coverletter.jobassistant_coverletter.job_application.pdf_generation_coverletter import pdf_cover_letter
# from pprint import pprint
from datetime import datetime
import boto3
from copy import deepcopy

s3 = boto3.resource('s3', region_name='us-west-2')
bucket = s3.Bucket('YOUR_S3_BUCKET')
positions_object = bucket.Object('positions.json')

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

# PERIPHERAL FUNCTIONS


def gen_version_number(number_length):
    """Generate a random string of letters and digits """
    letters_and_digits = string.ascii_letters + string.digits
    return ''.join(random.choice(letters_and_digits) for i in range(number_length))


# return position industry

def get_job_industry(position):
    """
    :return: position industry
    """
    if debug_filenames:
        fname = local_position_fname
        with open(fname, 'r',
                  encoding='utf-8') as f:
            data = json.load(f)
            industry = data[position]["parent_industry"]
            f.close()

        return industry
    else:

        environment, admin, password = check_environment()

        if environment == "http://127.0.0.1:8000":
            with open('./jobassistant_coverletter/jobassistant_coverletter/job_application/resources/positions.json', 'r',
                      encoding='utf-8') as f:
                data = json.load(f)
                industry = data[position]["parent_industry"]
                f.close()

            return industry

        elif environment == "https://YOUR_APP_HOST":
            data = json.loads(positions_object.get()['Body'].read())
            industry = data[position]["parent_industry"]

            return industry

        else:
            print("environment variable incorrect")

# return position sub-industry

def get_job_sub_industry(position):
    """
    :return: position sub-industry
    """
    if debug_filenames:
        fname = local_position_fname
        with open(fname, 'r',
                  encoding='utf-8') as f:
            data = json.load(f)
            sub_industry = data[position]["sub_industry"]
            f.close()

        return sub_industry

    else:
        environment, admin, password = check_environment()

        if environment == "http://127.0.0.1:8000":
            with open('./jobassistant_coverletter/jobassistant_coverletter/job_application/resources/positions.json', 'r',
                      encoding='utf-8') as f:
                data = json.load(f)
                sub_industry = data[position]["sub_industry"]
                f.close()

            return sub_industry

        elif environment == "https://YOUR_APP_HOST":
            data = json.loads(positions_object.get()['Body'].read())
            sub_industry = data[position]["sub_industry"]

            return sub_industry

        else:
            print("environment variable incorrect")


# return all template text for a position

def templates(position):
    """
    see positions.json for structure
    :return: all template text for position cover letter
    """
    if debug_filenames:
        fname = local_position_fname
        with open(fname, 'r',
                  encoding='utf-8') as f:
            data = json.load(f)

            intro_template = data[position]["intro"]
            body_template = data[position]["body"]
            outro_template = data[position]["outro"]

            f.close()

        return intro_template, body_template, outro_template

    else:
        environment, admin, password = check_environment()

        if environment == "http://127.0.0.1:8000":
            with open('./jobassistant_coverletter/jobassistant_coverletter/job_application/resources/positions.json', 'r',
                      encoding='utf-8') as f:
                data = json.load(f)

                intro_template = data[position]["intro"]
                body_template = data[position]["body"]
                outro_template = data[position]["outro"]

                f.close()

            return intro_template, body_template, outro_template

        elif environment == "https://YOUR_APP_HOST":
            data = json.loads(positions_object.get()['Body'].read())
            intro_template = data[position]["intro"]
            body_template = data[position]["body"]
            outro_template = data[position]["outro"]

            return intro_template, body_template, outro_template


def check_position_exists(position):
    if debug_filenames:
        fname = local_position_fname
        with open(fname, 'r',
                  encoding='utf-8') as f:
            data = json.load(f)

            try:
                position_status = data[position]
            except KeyError:
                position_status = False
                # print("position not in database.")

            f.close()

        return position_status

    else:
        environment, admin, password = check_environment()

        if environment == "http://127.0.0.1:8000":
            with open('./jobassistant_coverletter/jobassistant_coverletter/job_application/resources/positions.json', 'r',
                      encoding='utf-8') as f:
                data = json.load(f)

                try:
                    position_status = data[position]
                except KeyError:
                    position_status = False
                    # print("position not in database.")

                f.close()

            return position_status

        elif environment == "https://YOUR_APP_HOST":

            data = json.loads(positions_object.get()['Body'].read())

            try:
                position_status = data[position]
            except KeyError:
                position_status = False

            return position_status


# PRIMARY FUNCTIONS

# Cover Letter Construction

def get_last_name_and_gender_prefix(first_name, last_name, female_prefix, male_prefix, diagnostic_report):
    """
    return person's title (Mr. / Mrs etc) based on their name using a trained ML classifier
    gender-guesser library : https://pypi.org/project/gender-guesser/
    """
    g = gender.Detector()
    gender_checked = g.get_gender(first_name)
    if gender_checked == "female":
        title = female_prefix + last_name.title()
        diagnostic_report["get_last_name_and_gender_prefix"]["gender"] = gender_checked
    elif gender_checked == "male":
        title = male_prefix + last_name.title()
        diagnostic_report["get_last_name_and_gender_prefix"]["gender"] = gender_checked
    else:
        title = first_name + " " + last_name
        diagnostic_report["get_last_name_and_gender_prefix"]["gender"] = "UNKNOWN"

    diagnostic_report["get_last_name_and_gender_prefix"]["title"] = title
    return title, diagnostic_report


def addressed_to(contact_raw, company, recruitment_titles, diagnostic_report):
    """
    contact is a string containing first and last name
    generates addressee line for the beginning of the cover letter (ex: Dear Laura, OR Dear head of recruitment at David Jones)
    Will choose 2 names only. Has handling for omitting a middle or extra names if provided.
    """

    # standard_intro only where name is supplied
    standard_intro = "Dear {},"

    # intro_if_no_name_provided only for empty name, as it uses "recruitment manager at COMPANY" instead
    intro_if_no_name_provided = "Dear {} at {},"

    if contact_raw:

        if contact_raw == "skip":
            recruitment_title = random.choice(recruitment_titles)
            addressee = intro_if_no_name_provided.format(recruitment_title, company)
            diagnostic_report["addressed_to"]["intro_chosen"] = intro_if_no_name_provided
            diagnostic_report["addressed_to"]["contact_provided"] = False

        else:

            contact = contact_raw.capitalize()
            # number of names must be >= 1

            diagnostic_report["addressed_to"]["intro_chosen"] = standard_intro

            diagnostic_report["addressed_to"]["contact_provided"] = True

            number_of_names = len(contact.split())
            diagnostic_report["addressed_to"]["number_of_names"] = number_of_names

            addressee = ""

            if number_of_names == 1:
                names_seperated = contact.split()
                first_name = names_seperated[0]
                addressee = standard_intro.format(first_name.title())

            else:
                # number of names must be > 1
                # in the case of a name with 5 words, always take onyl first and last name

                names_seperated = contact.split()
                first_name = names_seperated[0].title()
                last_name = names_seperated[-1].title()
                ms = "Ms. "
                mr = "Mr. "
                output, diagnostic_report = get_last_name_and_gender_prefix(first_name, last_name, ms, mr,
                                                                            diagnostic_report)
                addressee = standard_intro.format(output)

    else:
        recruitment_title = random.choice(recruitment_titles)
        addressee = intro_if_no_name_provided.format(recruitment_title, company)
        diagnostic_report["addressed_to"]["intro_chosen"] = intro_if_no_name_provided
        diagnostic_report["addressed_to"]["contact_provided"] = False

    diagnostic_report["addressed_to"]["compiled_addressee_line"] = addressee

    return addressee, diagnostic_report


# generate introductory sentence - called the 'intro plug'

def intro_plug_sentence(company, position, intro_plug_sentences_imported, diagnostic_report):
    intro_sentences = deepcopy(intro_plug_sentences_imported)

    print("DEBUG 5.7")
    # pprint(diagnostic_report, width=1000)
    print("intro sentences passed from general templates: ", intro_sentences)
    intro_plug_chosen = random.choice(intro_sentences)
    print(education_sentences_one_degree)
    print("intro sentence chosen: ", intro_plug_chosen)
    diagnostic_report["intro_plug_sentence"]["intro_plug_chosen"] = intro_plug_chosen

    print("DEBUG 5.7")
    sentence = intro_plug_chosen.pop(0)

    fillers_order = []
    fillers_correct = True

    for i in intro_plug_chosen:
        if i == "position":
            fillers_order.append(position)

        elif i == "company":
            fillers_order.append(company)

        else:
            logging.critical('Generic template for intro_plug_sentence is WRONG.')
            fillers_correct = False

    intro_plug_compiled = sentence.format(*fillers_order)

    diagnostic_report["intro_plug_sentence"]["compiled_intro_plug"] = intro_plug_compiled

    if not fillers_correct:
        intro_plug_compiled = None

    return intro_plug_compiled, diagnostic_report


def education_sentence(education_history, industry, education_sentences_one_degree_imported_in,
                       education_sentences_multiple_degrees_imported_in, diagnostic_report):
    education_sentences_one_degree_imported = deepcopy(education_sentences_one_degree_imported_in)

    education_sentences_multiple_degrees_imported = deepcopy(education_sentences_multiple_degrees_imported_in)

    """
    generate a sentence about the users education and industry experience, based on experience listed in resume.
    It will only include the sentence if the experience is relevant to the position being applied for.
    Each position in the database has a list of "related industries".
    It caters for writing a sentence with a maximum of 2 degrees. If more than 2 are present, they will be ignored.

    Expected JSON format:

        {
            "degree": "Bachelor of Arts in Marketing, Minor in Graphic Arts",
            "institution_name": "University of Melbourne",
            "start_date": "2000",
            "end_date": "2003"
        }
    """

    if education_history:

        diagnostic_report["education_sentence"]["education_history_provided"] = True

        list_of_degrees = ""

        if debug_filenames:
            fname = local_industries_fname
            with open(fname, 'r', encoding='utf-8') as f:
                data = json.load(f)

                try:
                    list_of_degrees = data[industry]["related_degrees"]
                    diagnostic_report["education_sentence"]["list_of_degrees"] = list_of_degrees
                except KeyError:
                    list_of_degrees = "Key Error - check database"
                f.close()
        else:

            environment, admin, password = check_environment()

            if environment == "http://127.0.0.1:8000":
                with open('./jobassistant_coverletter/jobassistant_coverletter/job_application/resources/industries.json', 'r',
                          encoding='utf-8') as f:
                    data = json.load(f)

                    try:
                        list_of_degrees = data[industry]["related_degrees"]
                        diagnostic_report["education_sentence"]["list_of_degrees"] = list_of_degrees
                    except KeyError:
                        list_of_degrees = "Key Error - check database"

                    f.close()

            elif environment == "https://YOUR_APP_HOST":

                data = json.loads(positions_object.get()['Body'].read())

                try:
                    list_of_degrees = data[industry]["related_degrees"]
                    diagnostic_report["education_sentence"]["list_of_degrees"] = list_of_degrees
                except KeyError:
                    list_of_degrees = "Key Error - check database"

        if list_of_degrees:

            degrees_chosen_for_inclusion = []

            # filter out only degrees related to the job
            for i in education_history:

                list_of_words_in_degree = i['degree'].split()

                for each_word in list_of_words_in_degree:

                    # slugify strips all spaces and symbols
                    word_cleaned = slugify(each_word)

                    if word_cleaned in list_of_degrees:
                        degrees_chosen_for_inclusion.append([i['degree'], i['institution_name']])

            if degrees_chosen_for_inclusion:

                diagnostic_report["education_sentence"]["degrees_chosen_for_inclusion"] = degrees_chosen_for_inclusion

                fillers_correct = True

                diagnostic_report["education_sentence"]["fillers_correct"] = fillers_correct

                if len(degrees_chosen_for_inclusion) == 1:
                    chosen_education_sentence = random.choice(education_sentences_one_degree_imported)
                    diagnostic_report["education_sentence"]["chosen_education_sentence"] = chosen_education_sentence

                    sentence = chosen_education_sentence.pop(0)

                    ordered_fillers = []

                    for i in chosen_education_sentence:
                        if i == "industry":
                            ordered_fillers.append(industry)
                        elif i == "degree":
                            ordered_fillers.append(degrees_chosen_for_inclusion[0][0])
                        elif i == "institution":
                            ordered_fillers.append(degrees_chosen_for_inclusion[0][1])
                        else:
                            logging.critical('Generic template for education sentence is WRONG.')
                            fillers_correct = False
                            diagnostic_report["education_sentence"]["fillers_correct"] = fillers_correct

                    diagnostic_report["education_sentence"]["list_of_sentence_fillers"] = ordered_fillers

                    education_sentence_compiled = sentence.format(*ordered_fillers)

                else:

                    chosen_education_sentence = random.choice(education_sentences_multiple_degrees_imported)

                    sentence = chosen_education_sentence.pop(0)

                    ordered_fillers = []

                    for i in chosen_education_sentence:
                        if i == "industry":
                            ordered_fillers.append(industry)
                        elif i == "degree_1":
                            ordered_fillers.append(degrees_chosen_for_inclusion[0][0])
                        elif i == "institution_1":
                            ordered_fillers.append(degrees_chosen_for_inclusion[0][1])
                        elif i == "degree_2":
                            ordered_fillers.append(degrees_chosen_for_inclusion[1][0])
                        elif i == "institution_2":
                            ordered_fillers.append(degrees_chosen_for_inclusion[1][1])
                        else:
                            logging.critical('Generic template for education sentence is WRONG.')
                            fillers_correct = False
                            diagnostic_report["education_sentence"]["fillers_correct"] = fillers_correct

                    education_sentence_compiled = sentence.format(*ordered_fillers)

            else:
                education_sentence_compiled = None
                diagnostic_report["education_sentence"]["degrees_chosen_for_inclusion"] = None
        else:
            education_sentence_compiled = None
            diagnostic_report["education_sentence"]["degrees_chosen_for_inclusion"] = None

    else:
        education_sentence_compiled = None
        diagnostic_report["education_sentence"]["education_history_provided"] = False

    diagnostic_report["education_sentence"]["compiled_sentence"] = education_sentence_compiled

    return education_sentence_compiled, diagnostic_report


def experience_sentence(experience, position_industry, position_sub_industry, position, experience_sentences_imported,
                        diagnostic_report):
    """
    :return: sentence about experience the user has had in industry for which they are applying.
    """

    experience_sentences_in = deepcopy(experience_sentences_imported)

    if experience:

        diagnostic_report["experience_sentence"]["experience_provided"] = True

        total_years = 0

        for i in experience:
            if i["industry_name"] == position_industry:
                total_years += (datetime.strptime(i["work_end_date"], '%Y-%m-%d').year - datetime.strptime(
                    i["work_start_date"], '%Y-%m-%d').year)

        diagnostic_report["experience_sentence"]["years_in_the_industry"] = total_years

        selected_sentence_groups = []

        fillers_correct = True

        if total_years:

            for sentence_group in experience_sentences_in:
                selected_sentence_groups.append(sentence_group)

        else:

            for sentence_group in experience_sentences_in:
                total_years_filler_exists = False

                for element in sentence_group:
                    if element == "total_years":
                        total_years_filler_exists = True
                    else:
                        pass

                if total_years_filler_exists:
                    pass
                else:
                    selected_sentence_groups.append(sentence_group)

        diagnostic_report["experience_sentence"]["chosen_sentence"] = selected_sentence_groups

        single_sentence_group = random.choice(selected_sentence_groups)

        sentence = single_sentence_group.pop(0)
        # EXAMPLE: [['As a successful {} and spanning {} years of experience,
        # I can bring substantial knowledge and experience to this role.', 'position', 'total_years']]

        ordered_fillers = []

        for i in single_sentence_group:

            if i == "total_years":
                ordered_fillers.append(str(total_years))
            elif i == "position_sub_industry":
                ordered_fillers.append(position_sub_industry)
            elif i == "position":
                ordered_fillers.append(position)
            elif i == "position_industry":
                ordered_fillers.append(position_industry)
            else:
                logging.critical('Generic template for experience sentence is WRONG.')
                print("ARGHHHH", i)
                fillers_correct = False

        diagnostic_report["experience_sentence"]["fillers_correct"] = fillers_correct

        if not fillers_correct:
            experience_sentence_compiled = None
        else:
            experience_sentence_compiled = sentence.format(*ordered_fillers)

    else:
        experience_sentence_compiled = None

    diagnostic_report["experience_sentence"]["compiled_sentence"] = experience_sentence_compiled

    return experience_sentence_compiled, diagnostic_report


def selected_accomplishments_dot_points(position, experience, selected_accomplishments_dot_points_imported_in,
                                        diagnostic_report):
    """
    check if position user is applying for is identical to a prior position they have worked at
    if so, choose 1 at random
    get the chosen position's selected accomplishments from resume in order to pass them to the cover letter
    """

    selected_accomplishments_dot_points_imported = deepcopy(selected_accomplishments_dot_points_imported_in)

    if experience:
        diagnostic_report["selected_accomplishments_dot_points_sentence"][
            "experience_provided"] = True

        list_of_identical_positions = []
        list_of_selected_accomplishments = []

        previous_company = ""

        for i in experience:
            # note - in future make this less strict - instead search the similar positions
            if position.lower() == i["position_name"]:
                list_of_identical_positions.append(position)

        diagnostic_report["selected_accomplishments_dot_points_sentence"][
            "list_of_identical_positions"] = list_of_identical_positions

        if len(list_of_identical_positions) == 0:
            list_of_selected_accomplishments = None
            selection_pre_points_line = None
        else:
            chosen_position = random.choice(list_of_identical_positions)

            diagnostic_report["selected_accomplishments_dot_points_sentence"][
                "chosen_position"] = chosen_position

            for k in experience:

                if chosen_position == k["position_name"]:

                    if k["selected_accomplishment_1"]:
                        list_of_selected_accomplishments.append(k["selected_accomplishment_1"])
                    else:
                        pass

                    if k["selected_accomplishment_2"]:
                        list_of_selected_accomplishments.append(k["selected_accomplishment_2"])
                    else:
                        pass

                    if k["selected_accomplishment_3"]:
                        list_of_selected_accomplishments.append(k["selected_accomplishment_3"])
                    else:
                        pass

                    previous_company = k["company_name"]
                else:
                    pass

            chosen_sentence = random.choice(selected_accomplishments_dot_points_imported)

            diagnostic_report["selected_accomplishments_dot_points_sentence"][
                "chosen_sentence"] = chosen_sentence

            sentence = chosen_sentence.pop(0)

            ordered_fillers = []

            fillers_correct = True

            for s in chosen_sentence:
                if s == "previous_company":
                    ordered_fillers.append(previous_company)
                else:
                    logging.critical('Generic template for selected dot points sentence is WRONG.')
                    fillers_correct = False

            diagnostic_report["selected_accomplishments_dot_points_sentence"]["fillers_correct"] = fillers_correct

            if not fillers_correct:
                list_of_selected_accomplishments = None
                selection_pre_points_line = None
            else:
                selection_pre_points_line = sentence.format(*ordered_fillers)

    else:

        list_of_selected_accomplishments = None
        selection_pre_points_line = None

    diagnostic_report["selected_accomplishments_dot_points_sentence"][
        "selection_pre_points_line"] = selection_pre_points_line
    diagnostic_report["selected_accomplishments_dot_points_sentence"][
        "list_of_selected_accomplishments"] = list_of_selected_accomplishments

    return list_of_selected_accomplishments, selection_pre_points_line, diagnostic_report


def signoff_name_sentence(first_name, middle_name, last_name, diagnostic_report):
    list_names = []

    if first_name:
        diagnostic_report["signoff_name_sentence"][
            "first_name_provided"] = first_name
        list_names.append(first_name)
    else:
        pass

    if middle_name:
        diagnostic_report["signoff_name_sentence"][
            "middle_name_provided"] = middle_name
        first_char = middle_name[:1]
        upper_case_first_char = first_char.title()
        list_names.append(upper_case_first_char)
    else:
        pass

    if last_name:
        diagnostic_report["signoff_name_sentence"][
            "last_name_provided"] = last_name
        list_names.append(last_name)
    else:
        pass

    signoff_name_sentence_compiled = ""

    diagnostic_report["signoff_name_sentence"][
        "list_names"] = list_names

    if list_names:

        if len(list_names) == 1:
            signoff_name_sentence_compiled = list_names[0]
        elif len(list_names) == 2:
            signoff_name_sentence_compiled = list_names[0] + " " + list_names[1]
        elif len(list_names) == 3:
            signoff_name_sentence_compiled = list_names[0] + " " + list_names[1] + " " + list_names[2]
        else:
            signoff_name_sentence_compiled = None
    else:
        signoff_name_sentence_compiled = None

    diagnostic_report["signoff_name_sentence"][
        "signoff_name_sentence_compiled"] = signoff_name_sentence_compiled

    if isinstance(signoff_name_sentence_compiled, str):
        pass
    else:
        signoff_name_sentence_compiled = None

    return signoff_name_sentence_compiled, diagnostic_report


def string_to_list(string):
    no_double_spaces = " ".join(string.split())
    no_trailing_spaces = no_double_spaces.strip()
    final_output = no_trailing_spaces.split(',')
    return final_output


def assign_to_paragraphs(
        number_of_paragraphs,
        an_intro_plug_sentence,
        an_education_sentence,
        an_experience_sentence,
        list_of_selected_accomplishments,
        selection_pre_points_line,
        an_outro_sentence,

        intro_template,
        body_templates,
        outro_template,

        answers_to_general_questions,
        answers_to_custom_body_templates,

        diagnostic_report
):
    """
    answers_to_general_questions example:
    {1: {'answer': "completed a giant project called this...", 'lead_in': "A great example of when I did this is when I "}, {...}}
    "1" is the ID for the question.

    NOTE: The difference between "answers_to_general_questions", and "answers_to_custom_body_templates"

    answers_to_general_questions: gets appended to "extra_sentences" which then gets appended
    randomly to one of the cover letter paragraphs

    answers_to_custom_body_templates: passed into method that selects from the "body" templates
    in positions.json for the position. If a custom answer is provided for a body template
    that has a matching ID, it will use user's response instead of the default text.
    """

    diagnostic_report["assign_to_paragraphs"][
        "initial_variables"]["number_of_paragraphs"] = number_of_paragraphs

    diagnostic_report["assign_to_paragraphs"][
        "initial_variables"]["a_intro_plug_sentence"] = an_intro_plug_sentence

    diagnostic_report["assign_to_paragraphs"][
        "initial_variables"]["a_education_sentence"] = an_education_sentence

    diagnostic_report["assign_to_paragraphs"][
        "initial_variables"]["a_experience_sentence"] = an_experience_sentence

    diagnostic_report["assign_to_paragraphs"][
        "initial_variables"]["list_of_selected_accomplishments"] = list_of_selected_accomplishments

    diagnostic_report["assign_to_paragraphs"][
        "initial_variables"]["selection_pre_points_line"] = selection_pre_points_line

    diagnostic_report["assign_to_paragraphs"][
        "initial_variables"]["a_outro_sentence"] = an_outro_sentence

    diagnostic_report["assign_to_paragraphs"][
        "initial_variables"]["intro_template"] = intro_template

    diagnostic_report["assign_to_paragraphs"][
        "initial_variables"]["body_templates"] = body_templates

    diagnostic_report["assign_to_paragraphs"][
        "initial_variables"]["outro_template"] = outro_template

    diagnostic_report["assign_to_paragraphs"][
        "initial_variables"]["answers_to_general_questions"] = answers_to_general_questions

    diagnostic_report["assign_to_paragraphs"][
        "initial_variables"]["answers_to_custom_body_templates"] = answers_to_custom_body_templates

    # Create empty list objects to store paragraph elements.
    # Max number of paragraphs is set in job_applications_settings.py
    paragraphs = [[] for i in range(number_of_paragraphs)]

    diagnostic_report["assign_to_paragraphs"][
        "number_of_paragraphs"] = len(paragraphs)

    # Assign Introduction Elements
    chosen_intro = random.choice(intro_template)

    diagnostic_report["assign_to_paragraphs"][
        "chosen_intro"] = chosen_intro

    introduction_elements = [an_intro_plug_sentence, chosen_intro['text']]

    for introduction_element in introduction_elements:
        paragraphs[0].append(introduction_element)

    diagnostic_report["assign_to_paragraphs"][
        "first_paragraph"] = paragraphs[0]

    # Assign Body Templates

    body_templates_selected = []

    if answers_to_custom_body_templates:

        diagnostic_report["assign_to_paragraphs"][
            "answers_to_custom_body_templates_provided"] = True

        # EXAMPLE RESPONSE FROM USER FOR POSITION

        # answers_to_custom_body_templates = {
        #     'response_1': {
        #         'id': specialist_questions_ids[0],
        #         'user_response': first_specialist_qu_answer
        #     },
        #     'response_2': {
        #         'id': specialist_questions_ids[1],
        #         'user_response': second_specialist_qu_answer
        #     }
        # }

        # iterate through each "body template" for the position
        for body_template in body_templates:

            custom_response_appended = False

            # iterate through each answer supplied by user (EXAMPLE RESPONSE ABOVE)
            for custom_answer_key, custom_answer_value in answers_to_custom_body_templates.items():

                # if the question ids match
                if body_template['id'] == int(custom_answer_value['id']):

                    diagnostic_report["assign_to_paragraphs"][
                        "id_matched_successful"] = True

                    # and if the user's answer is not empty
                    if custom_answer_value['user_response']:

                        diagnostic_report["assign_to_paragraphs"][
                            "custom_user_response_is_empty"] = False

                        # and if user's answer is not skip
                        if custom_answer_value['user_response'].lower() != "skip":

                            diagnostic_report["assign_to_paragraphs"][
                                "custom_user_response_is_skip"] = False

                            # and if question type is either list or button, then format accordingly
                            if body_template['type'] == 'list' or body_template['type'] == 'button':

                                try:
                                    # response is passed in as a string delim by commas "django,rails,spring"

                                    # first, convert string to list so can count the elements
                                    response_as_list = string_to_list(custom_answer_value['user_response'])

                                    # then convert back to a string this time with appropriate spacing to be
                                    # inserted into a sentence.
                                    response_as_sentence = ', '.join(map(str, response_as_list))

                                    # if there is only one element in response eg. "django", then pass element to
                                    # the template that can write for a single answer.
                                    # EXAMPLE: "In my career as a developer,
                                    # I have specialised in *django*, due to its large development community
                                    # and versatility in application."
                                    if len(response_as_list) == 1:
                                        body_templates_selected.append(
                                            body_template['custom_text_response_one_element'].format(*response_as_list))

                                    # otherwise pass the sentence containing the multiple answers as a single string
                                    # to the regular template: custom_text_response
                                    else:

                                        last_element = response_as_list[-1]
                                        new_last_element = "and " + last_element
                                        response_as_list[-1] = new_last_element
                                        response_as_sentence = ', '.join(map(str, response_as_list))

                                        body_templates_selected.append(
                                            body_template['custom_text_response'].format(response_as_sentence))

                                    diagnostic_report["assign_to_paragraphs"][
                                        "question_type_matched_successfully"] = True

                                    custom_response_appended = True

                                except Exception as e:
                                    logging.critical(e)

                            # If the type of question is text, then pass the user response un-modified
                            # to template
                            elif body_template['type'] == 'text':

                                body_templates_selected.append(custom_answer_value['user_response'])

                                diagnostic_report["assign_to_paragraphs"][
                                    "question_type_matched_successfully"] = True

                                custom_response_appended = True

                            # Type of question is unknown or unspecified
                            else:
                                diagnostic_report["assign_to_paragraphs"][
                                    "question_type_matched_successfully"] = False

                        # Users response was skip
                        else:
                            diagnostic_report["assign_to_paragraphs"][
                                "custom_user_response_is_skip"] = True

                    # Users response was empty
                    else:
                        diagnostic_report["assign_to_paragraphs"][
                            "custom_user_response_is_empty"] = True

                # IDs do not match
                else:
                    diagnostic_report["assign_to_paragraphs"][
                        "id_matched_successful"] = False

            if custom_response_appended:
                pass
            else:
                body_templates_selected.append(body_template['default_response'])

    else:
        # if no answers provided (response if empty {})
        # (example: during basic coverletter generation),
        # use default responses
        diagnostic_report["assign_to_paragraphs"][
            "answers_to_custom_body_templates_provided"] = False
        for a in body_templates:
            body_templates_selected.append(a['default_response'])

    diagnostic_report["assign_to_paragraphs"][
        "body_templates_selected"] = body_templates_selected

    for b in body_templates_selected:
        random_index = random.randint(1, (number_of_paragraphs - 1))
        paragraphs[random_index].append(b)

        # Assign Extra Sentences

    extra_sentences = []

    if an_education_sentence:
        extra_sentences.append(an_education_sentence)

        diagnostic_report["assign_to_paragraphs"][
            "an_education_sentence_appended"] = True

    else:
        diagnostic_report["assign_to_paragraphs"][
            "an_education_sentence_appended"] = False
        pass

    if an_experience_sentence:
        extra_sentences.append(an_experience_sentence)

        diagnostic_report["assign_to_paragraphs"][
            "an_experience_sentence_appended"] = True
    else:
        diagnostic_report["assign_to_paragraphs"][
            "an_experience_sentence_appended"] = False
        pass

    # RESPONSE FROM RASA:
    #
    # answers_to_general_questions = {
    #     'q1': {
    #         'answer': first_general_qu_answer,
    #         'lead_in': lead_ins[0]
    #     },
    #     'q2': {
    #         'answer': second_general_qu_answer,
    #         'lead_in': lead_ins[1]
    #     }
    # }

    if answers_to_general_questions:

        diagnostic_report["assign_to_paragraphs"][
            "general_questions_appended"] = True

        for custom_answer_key, custom_answer_value in answers_to_general_questions.items():
            if custom_answer_value['answer'].lower() != "skip":
                answer = custom_answer_value['answer']
                extra_sentences.append(answer)
            else:
                pass

    else:
        diagnostic_report["assign_to_paragraphs"][
            "general_questions_appended"] = False

    diagnostic_report["assign_to_paragraphs"][
        "extra_sentences"] = extra_sentences

    for c in extra_sentences:
        random_index = random.randint(1, (number_of_paragraphs - 1))
        paragraphs[random_index].append(c)

    final_selected_accomplishments = {}

    if list_of_selected_accomplishments and selection_pre_points_line:

        diagnostic_report["assign_to_paragraphs"][
            "selected_accomplishments_provided"] = True

        select_accomplishments_paragraph_index = random.randint(1, (number_of_paragraphs - 1))

        final_selected_accomplishments["list_of_accomplishments"] = list_of_selected_accomplishments
        final_selected_accomplishments["pre_points_line"] = selection_pre_points_line
        final_selected_accomplishments["paragraph_index"] = select_accomplishments_paragraph_index

        new_lines = "\n" + "\n"

        selected_accomplishments_paragraph = selection_pre_points_line + new_lines

        for d in list_of_selected_accomplishments:
            selected_accomplishments_paragraph += new_lines
            selected_accomplishments_paragraph += d

        # insert after the first paragraph, and before the last paragraph
        paragraphs.insert(random.randint(1, (number_of_paragraphs - 1)), [selected_accomplishments_paragraph])

    else:
        diagnostic_report["assign_to_paragraphs"][
            "selected_accomplishments_provided"] = False
        pass

    diagnostic_report["assign_to_paragraphs"][
        "final_selected_accomplishments"] = final_selected_accomplishments

    diagnostic_report["assign_to_paragraphs"][
        "selection_pre_points_line"] = selection_pre_points_line

    # Assign Conclusion Elements

    if outro_template:

        diagnostic_report["assign_to_paragraphs"][
            "outro_template_provided"] = True

        outro_template_selected = random.choice(outro_template)

        diagnostic_report["assign_to_paragraphs"][
            "outro_template_selected"] = outro_template_selected

        paragraphs[-1].append(outro_template_selected['text'])

        paragraphs[-1].append(an_outro_sentence)

    else:

        diagnostic_report["assign_to_paragraphs"][
            "outro_template_provided"] = False

    # Assemble Paragraphs

    paragraphs_combined = []

    for e in paragraphs:
        paragraphs_combined.append(' '.join(e))

    # remove empty paragraphs

    paragraphs_combined_cleaned = []

    for f in paragraphs_combined:
        if f:
            paragraphs_combined_cleaned.append(f)

    diagnostic_report["assign_to_paragraphs"][
        "paragraphs_combined_cleaned"] = paragraphs_combined_cleaned

    return paragraphs_combined_cleaned, final_selected_accomplishments, diagnostic_report


def write_cover_letter(  # function to be called after initial on-baording stage of chat (4 qus) and also at the end
        company_raw,  # Entity extracted from chat passed from Rasa
        position_title,  # Entity extracted from chat passed from Rasa
        raw_position,  # Raw position
        position_ad,  # Entity extracted from chat passed from Rasa
        contact,  # Entity extracted from chat passed from Rasa
        position_industry,  # Done through API in Rasa Custom Actions after reconciling position- related industry
        position_sub_industry,  # Done through API in Rasa Custom Actions after reconciling position- related sub ind
        user_id_diagnostics,
        resume,  # Done through API in Rasa Custom Actions
        answers_to_general_questions,  # For personalizing resume cover letter later, emtpy dic initially
        answers_to_custom_body_templates  # For personalizing resume cover letter later, emtpy dic initially
):
    """
    NOTE: the "contact" param is the person to address the cover letter too.
    """

    diagnostic_report = create_report_instance()

    position_exists = check_position_exists(position_title)

    if position_exists:

        diagnostic_report["write_cover_letter"][
            "initial_variables"]["user_id"] = user_id_diagnostics

        diagnostic_report["write_cover_letter"][
            "initial_variables"]["company_raw"] = company_raw

        diagnostic_report["write_cover_letter"][
            "initial_variables"]["position"] = position_title

        diagnostic_report["write_cover_letter"][
            "initial_variables"]["raw_position"] = raw_position

        diagnostic_report["write_cover_letter"][
            "initial_variables"]["position_description"] = position_ad

        diagnostic_report["write_cover_letter"][
            "initial_variables"]["contact"] = contact

        diagnostic_report["write_cover_letter"][
            "initial_variables"]["position_industry"] = position_industry

        diagnostic_report["write_cover_letter"][
            "initial_variables"]["position_sub_industry"] = position_sub_industry

        diagnostic_report["write_cover_letter"][
            "initial_variables"]["resume"] = resume

        diagnostic_report["write_cover_letter"][
            "initial_variables"]["answers_to_general_questions"] = answers_to_general_questions

        diagnostic_report["write_cover_letter"][
            "initial_variables"]["answers_to_custom_body_templates"] = answers_to_custom_body_templates

        # for debugging
        # pprint(resume)

        # if resume is not empty
        if resume:

            diagnostic_report["write_cover_letter"][
                "resume_exists"] = True

            # and if resume is a dictionary
            if isinstance(resume, dict):

                print("THIS IS THE RESUME: ")
                print(resume)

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

                    ##

                if resume["address"]:
                    address = resume["address"]
                else:
                    address = ""

                if resume["phone"]:
                    phone = resume["phone"]
                else:
                    phone = ""

                if resume["email"]:
                    email = resume["email"]
                else:
                    email = ""

                    ##

                if resume["experience"]:
                    experience = resume["experience"]
                else:
                    experience = []

                if resume["education"]:
                    education = resume["education"]
                else:
                    education = []

                if resume["referees"]:
                    referees = resume["referees"]
                else:
                    referees = []

                    ##

                if resume["profile_summary"]:
                    profile_summary = resume["profile_summary"]
                else:
                    profile_summary = ""

                if resume["skills_tags"]:
                    skills = resume["skills_tags"]
                else:
                    skills = []

                if resume["tools_tags"]:
                    tools = resume["tools_tags"]
                else:
                    tools = []

            else:

                first_name = ""
                middle_name = ""
                last_name = ""

                address = ""
                phone = ""
                email = ""

                experience = []
                education = []
                referees = []

                profile_summary = ""
                skills = []
        else:

            diagnostic_report["write_cover_letter"][
                "resume_exists"] = False

            first_name = ""
            middle_name = ""
            last_name = ""

            address = ""
            phone = ""
            email = ""

            experience = []
            education = []
            referees = []

            profile_summary = ""
            skills = []

        company = company_raw.title()

        # introduction
        addressee_compiled, diagnostic_report = addressed_to(contact, company, recruitment_titles, diagnostic_report)
        intro_plug_sentence_compiled, diagnostic_report = intro_plug_sentence(company, raw_position,
                                                                              intro_plug_sentences,
                                                                              diagnostic_report)

        # extras
        education_sentence_compiled, diagnostic_report = education_sentence(education, position_industry,
                                                                            education_sentences_one_degree,
                                                                            education_sentences_two_degrees,
                                                                            diagnostic_report)

        experience_sentence_compiled, diagnostic_report = experience_sentence(experience, position_industry,
                                                                              position_sub_industry,
                                                                              position_title,
                                                                              experience_sentences, diagnostic_report)

        selected_accomplishments_points_compiled, pre_points_line_compiled, diagnostic_report = selected_accomplishments_dot_points(
            position_title,
            experience,
            selected_accomplishments_dot_points_sentences, diagnostic_report)

        # from templates
        intro_template, body_template, outro_template = templates(position_title)

        generic_outro_sentence_compiled = random.choice(outro_sentences)
        generic_conclusion_compiled = random.choice(conclusion_sentences)
        generic_sign_off_compiled = random.choice(sign_offs)
        candidate_name_compiled, diagnostic_report = signoff_name_sentence(first_name, middle_name, last_name,
                                                                           diagnostic_report)

        paragraphs, selected_accomplishments_dictionary, diagnostic_report = assign_to_paragraphs(
            NUMBER_OF_PARAGRAPHS,
            intro_plug_sentence_compiled,
            education_sentence_compiled,
            experience_sentence_compiled,
            selected_accomplishments_points_compiled,
            pre_points_line_compiled,
            generic_outro_sentence_compiled,

            intro_template,
            body_template,
            outro_template,

            answers_to_general_questions,
            answers_to_custom_body_templates,

            diagnostic_report
        )

        new_lines = "\n\n"

        letter = addressee_compiled + new_lines

        diagnostic_report["write_cover_letter"][
            "paragraphs"] = paragraphs

        for i in paragraphs:
            letter += i
            letter += new_lines

        if isinstance(candidate_name_compiled, str):
            letter += generic_conclusion_compiled + \
                      new_lines + \
                      generic_sign_off_compiled + \
                      new_lines + \
                      candidate_name_compiled
        else:
            letter += generic_conclusion_compiled + new_lines + generic_sign_off_compiled

        components = {"addressee": addressee_compiled,
                      "paragraphs": paragraphs,
                      "conclusion": generic_conclusion_compiled,
                      "sign_off": generic_sign_off_compiled,
                      "candidate_name": candidate_name_compiled,
                      "position_contact": contact,
                      "company": company,
                      "selected_accomplishments": selected_accomplishments_dictionary,
                      }

        diagnostic_report["write_cover_letter"][
            "components"] = components

        diagnostic_report["write_cover_letter"][
            "letter"] = letter

        version_id = gen_version_number(10)

        if first_name and last_name:
            version_identifier = first_name + "_" + last_name + "_" + str(version_id)
        else:
            version_identifier = version_id

        pdf_cover_letter(components, version_identifier)

    else:
        letter = "JobAssistant is still learning how to write for this job. " \
                 "JobAssistant has noted that you wish to apply for this position in the " \
                 "future and should be able to write for it soon! In the meantime, " \
                 "JobAssistant wishes you all the best with applications for other positions!"

        components = None

    # pprint(diagnostic_report, width=1000)

    return letter, components, diagnostic_report

    # =====================End Cover Letter Construction =======================


if __name__ == "__main__":
    import doctest

    doctest.testmod()
    logging.basicConfig(stream=sys.stderr, level=logging.DEBUG)
