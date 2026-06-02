import csv
import time
import numpy
import multiprocessing
import itertools

from jobassistant_coverletter.jobassistant_coverletter.job_application.coverletter_permution_testing_version import \
    get_template_data, get_position_exists_data

import traceback

from jobassistant_coverletter.jobassistant_coverletter.job_application.coverletter_testing_perms_no_diagnostics import \
    write_cover_letter_test_no_diag


def setup_output():
    with open("errors_from_permutations.csv", 'w', newline='') as csvfile:
        fieldnames = ['ERROR', 'PARAMETERS']
        writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
        writer.writeheader()


def test_single(test_obj, temp_data, all_positions_data):
    l, c = write_cover_letter_test_no_diag(
        test_obj[0],  # company
        test_obj[1],  # position
        test_obj[2],  # position_ad (not used at the moment in coverletter.py)
        test_obj[3],  # contact coverletter is addressed to
        test_obj[4],  # Industry
        test_obj[5],  # Sub Industry
        temp_data,
        all_positions_data,
        {
            "first_name": test_obj[6],
            "middle_name": test_obj[7],
            "last_name": test_obj[8],
            "address": test_obj[9],
            "phone": test_obj[10],
            "email": test_obj[11],
            "profile_summary": test_obj[12],
            "skills": test_obj[13],
            "tools": test_obj[14],
            "experience": [
                {
                    "company_name": test_obj[15],
                    "company_location": test_obj[16],
                    "position_name": test_obj[17],
                    "current": test_obj[18],
                    "work_start_date": test_obj[19],
                    "work_end_date": test_obj[20],
                    "industry_name": test_obj[21],
                    "position_description": test_obj[22],
                    "selected_accomplishment_1": test_obj[23],
                    "selected_accomplishment_2": test_obj[24],
                    "selected_accomplishment_3": test_obj[25]
                },
                {
                    "company_name": test_obj[15],
                    "company_location": test_obj[16],
                    "position_name": test_obj[17],
                    "current": test_obj[18],
                    "work_start_date": test_obj[19],
                    "work_end_date": test_obj[20],
                    "industry_name": test_obj[21],
                    "position_description": test_obj[22],
                    "selected_accomplishment_1": test_obj[23],
                    "selected_accomplishment_2": test_obj[24],
                    "selected_accomplishment_3": test_obj[25]
                }
            ],
            "education": [
                {
                    "degree": test_obj[26],
                    "institution_name": test_obj[27],
                    "start_date": test_obj[28],
                    "end_date": test_obj[29]
                },
                {
                    "degree": test_obj[26],
                    "institution_name": test_obj[27],
                    "start_date": test_obj[28],
                    "end_date": test_obj[29]
                }
            ],
            "referees": [
                {
                    "referee_name": test_obj[30],
                    "current_position": test_obj[31],
                    "phone": test_obj[32],
                    "email": test_obj[33]
                },
                {
                    "referee_name": test_obj[30],
                    "current_position": test_obj[31],
                    "phone": test_obj[32],
                    "email": test_obj[33]
                }
            ]
        },
        {
            'q1': {
                'answer': test_obj[34],
                'lead_in': test_obj[35]
            },
            'q2': {
                'answer': test_obj[34],
                'lead_in': test_obj[35]
            }
        },  #
        {'response_1': {'id': test_obj[36], 'user_response': test_obj[37]},
         'response_2': {'id': test_obj[36], 'user_response': test_obj[37]},
         'response_3': {'id': test_obj[36], 'user_response': test_obj[37]}}
    )
    # print("Letter: ", l)


def run_test(test_obj, writer_in, temp_data, positions_data_in):
    try:
        # print(test_obj)
        l, c = write_cover_letter_test_no_diag(
            test_obj[0],  # company
            test_obj[1],  # position
            test_obj[2],  # position_ad (not used at the moment in coverletter.py)
            test_obj[3],  # contact coverletter is addressed to
            test_obj[4],  # Industry
            test_obj[5],  # Sub Industry
            temp_data,
            positions_data_in,
            {
                "first_name": test_obj[6],
                "middle_name": test_obj[7],
                "last_name": test_obj[8],
                "address": test_obj[9],
                "phone": test_obj[10],
                "email": test_obj[11],
                "profile_summary": test_obj[12],
                "skills": test_obj[13],
                "tools": test_obj[14],
                "experience": [
                    {
                        "company_name": test_obj[15],
                        "company_location": test_obj[16],
                        "position_name": test_obj[17],
                        "current": test_obj[18],
                        "work_start_date": test_obj[19],
                        "work_end_date": test_obj[20],
                        "industry_name": test_obj[21],
                        "position_description": test_obj[22],
                        "selected_accomplishment_1": test_obj[23],
                        "selected_accomplishment_2": test_obj[24],
                        "selected_accomplishment_3": test_obj[25]
                    },
                    {
                        "company_name": test_obj[15],
                        "company_location": test_obj[16],
                        "position_name": test_obj[17],
                        "current": test_obj[18],
                        "work_start_date": test_obj[19],
                        "work_end_date": test_obj[20],
                        "industry_name": test_obj[21],
                        "position_description": test_obj[22],
                        "selected_accomplishment_1": test_obj[23],
                        "selected_accomplishment_2": test_obj[24],
                        "selected_accomplishment_3": test_obj[25]
                    }
                ],
                "education": [
                    {
                        "degree": test_obj[26],
                        "institution_name": test_obj[27],
                        "start_date": test_obj[28],
                        "end_date": test_obj[29]
                    },
                    {
                        "degree": test_obj[26],
                        "institution_name": test_obj[27],
                        "start_date": test_obj[28],
                        "end_date": test_obj[29]
                    }
                ],
                "referees": [
                    {
                        "referee_name": test_obj[30],
                        "current_position": test_obj[31],
                        "phone": test_obj[32],
                        "email": test_obj[33]
                    },
                    {
                        "referee_name": test_obj[30],
                        "current_position": test_obj[31],
                        "phone": test_obj[32],
                        "email": test_obj[33]
                    }
                ]
            },
            {
                'q1': {
                    'answer': test_obj[34],
                    'lead_in': test_obj[35]
                },
                'q2': {
                    'answer': test_obj[34],
                    'lead_in': test_obj[35]
                }
            },  #
            {'response_1': {'id': test_obj[36], 'user_response': test_obj[37]},
             'response_2': {'id': test_obj[36], 'user_response': test_obj[37]},
             'response_3': {'id': test_obj[36], 'user_response': test_obj[37]}}
        )
        # print("Letter: ", l)

    except Exception as e:
        # print(traceback.format_exc())
        writer_in.writerow({'ERROR': e, 'PARAMETERS': test_obj})



def run_test_threaded(test_obj, writer, temp_data, positions_data):
    try:
        # print(test_obj)
        l, c, = write_cover_letter(
            test_obj[0],  # company
            test_obj[1],  # position
            test_obj[2],  # position_ad (not used at the moment in coverletter.py)
            test_obj[3],  # contact coverletter is addressed to
            test_obj[4],  # Industry
            test_obj[5],  # Sub Industry
            temp_data,
            positions_data,
            {
                "first_name": test_obj[6],
                "middle_name": test_obj[7],
                "last_name": test_obj[8],
                "address": test_obj[9],
                "phone": test_obj[10],
                "email": test_obj[11],
                "profile_summary": test_obj[12],
                "skills": test_obj[13],
                "tools": test_obj[14],
                "experience": [
                    {
                        "company_name": test_obj[15],
                        "company_location": test_obj[16],
                        "position_name": test_obj[17],
                        "current": test_obj[18],
                        "work_start_date": test_obj[19],
                        "work_end_date": test_obj[20],
                        "industry_name": test_obj[21],
                        "position_description": test_obj[22],
                        "selected_accomplishment_1": test_obj[23],
                        "selected_accomplishment_2": test_obj[24],
                        "selected_accomplishment_3": test_obj[25]
                    },
                    {
                        "company_name": test_obj[15],
                        "company_location": test_obj[16],
                        "position_name": test_obj[17],
                        "current": test_obj[18],
                        "work_start_date": test_obj[19],
                        "work_end_date": test_obj[20],
                        "industry_name": test_obj[21],
                        "position_description": test_obj[22],
                        "selected_accomplishment_1": test_obj[23],
                        "selected_accomplishment_2": test_obj[24],
                        "selected_accomplishment_3": test_obj[25]
                    }
                ],
                "education": [
                    {
                        "degree": test_obj[26],
                        "institution_name": test_obj[27],
                        "start_date": test_obj[28],
                        "end_date": test_obj[29]
                    },
                    {
                        "degree": test_obj[26],
                        "institution_name": test_obj[27],
                        "start_date": test_obj[28],
                        "end_date": test_obj[29]
                    }
                ],
                "referees": [
                    {
                        "referee_name": test_obj[30],
                        "current_position": test_obj[31],
                        "phone": test_obj[32],
                        "email": test_obj[33]
                    },
                    {
                        "referee_name": test_obj[30],
                        "current_position": test_obj[31],
                        "phone": test_obj[32],
                        "email": test_obj[33]
                    }
                ]
            },
            {
                'q1': {
                    'answer': test_obj[34],
                    'lead_in': test_obj[35]
                },
                'q2': {
                    'answer': test_obj[34],
                    'lead_in': test_obj[35]
                }
            },  #
            {'response_1': {'id': test_obj[36], 'user_response': test_obj[37]},
             'response_2': {'id': test_obj[36], 'user_response': test_obj[37]},
             'response_3': {'id': test_obj[36], 'user_response': test_obj[37]}}
        )
        # print("Letter: ", l)

    except Exception as e:
        # print(traceback.format_exc())
        pass

        writer.writerow({'ERROR': e, 'PARAMETERS': test_obj})


def calc_remaining(time_taken, total_left, metric):
    print(time_taken)
    return ((total_left / metric) * time_taken) / 60 / 60


if __name__ == "__main__":

    company = [
        "",
        "Lithium Industries,'.1234567890!@#$%^&*()",
    ]

    position = [
        "",
        "software developer,'.1234567890!@#$%^&*()",
    ]

    job_ad = [
        "",
        "job ad,'.1234567890!@#$%^&*()",
    ]

    contact_name = [
        "",
        "Laura",
    ]

    industry = [
        "",
        "information and communication technology",
    ]

    sub_industry = [
        "",
        "Software Engineering",
    ]

    # resume

    first_name = [
        "",
        "first_name, '.1234567890!@#$%^&*-()",
    ]

    middle_name = [
        "",
        "middle_name,'. 1234567890!@#$%^&*-()",
    ]

    last_name = [
        "",
        "last_name,'.1 234567890!@#$%^&*-()",
    ]

    address = [
        "115 Bulleen Rd, Balwyn North VIC 3104",
        "1234567890!@#$%^&*()",
    ]

    phone = [
        ""
        "+61(08)987234897",
    ]

    email = [
        ""
        "test@test3497.com"
    ]

    profile_summary = [
        ""
        "Highly creative and multitalented Graphic Designer",
    ]

    skills = [
        [],
        ["Website Design",
         "Video Editing",
         "Video Photomontages"]
    ]

    tools = [
        [],
        ["Website Design",
         "Video Editing",
         "Video Photomontages"]
    ]

    # experience

    current = [
        True,
        False,
        ''
    ]

    date = [
        "2016-04-02",
        ""
    ]

    selected_acc = [
        "",
        "selected acomplishment",
    ]

    # education

    degree = [
        "",
        "degree1234567890!@#$%^&*()",
    ]

    institution_name = [
        "",
        "melbourne1234567890!@#$%^&*()",
    ]

    # custom answer general questions

    answer_general = [
        "",
        "General question answer 1.1234567890!@#$%^&*()",
    ]

    leadin_general = [
        "",
        "General question leadin 1.1234567890!@#$%^&*()",
    ]

    general_questions = [
        answer_general,
        leadin_general
    ]

    # custom answer position questions

    id_position = [
        1,
    ]

    response_position = [
        '',
        "laravel,interesting,django",
        "I can rebase Git repos without breaking production."
    ]

    a = [
        company,  # 2
        position,  # 2
        job_ad,  # 2
        contact_name,  # 3
        industry,  # 3
        sub_industry,  # 3

        # personal
        first_name,  # 3
        middle_name,  # 3
        last_name,  # 3
        address,  # 2
        phone,  # 3
        email,  # 2
        profile_summary,  # 2
        skills,  # 4
        tools,  # 4

        # EXPERIENCE:

        company,  # 2
        address,  # 2
        position,  # 2
        current,  # 2
        date,  # 2
        date,  # 2
        industry,  # 2
        job_ad,  # 2
        selected_acc,  # 2
        selected_acc,  # 2
        selected_acc,  # 2

        # education

        position,  # 2
        position,  # 2
        date,  # 2
        date,  # 2

        # ref

        first_name,  # 2
        position,  # 2
        phone,  # 2
        email,  # 2
        #

        answer_general,  # 2
        leadin_general,  # 2
        id_position,  # 2
        response_position  # 2
    ]

    total_lens = []
    for j in a:
        total_lens.append(len(j))
        print(len(j))

    res = 1
    for idx, val in enumerate(total_lens):
        print(idx, val)
        res = val * res

    print(res)

    # print(len(list(itertools.product(*a))))
    solid_count = 0

    answer = input("continue? Y or N: ")

    if answer == "Y" or answer == "y":
        setup_output()
        start_time = time.time()
        metric_to_count = 100000000
        template_data = get_template_data()
        positions_data = get_position_exists_data()

        with open("errors_from_permutations.csv", 'a', newline='') as csvfile:
            fieldnames = ['PARAMETERS', 'ERROR']
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)

            for i in itertools.product(*a):
                # test_single(i, template_data, positions_data)
                # break
                run_test(i, writer, template_data, positions_data)
                res -= 1
                solid_count += 1

                if solid_count == metric_to_count:
                    print("hours left: ", calc_remaining((time.time() - start_time), res, metric_to_count))
                    # print("--- %s seconds ---" % (time.time() - start_time))
                    print(res)
                    solid_count = 0
                    start_time = time.time()
    else:
        pass
    print("end")

# import multiprocessing
#
# def spawn(counter):
#     print('Spawned',counter)
#
# if __name__ == '__main__':
#     counter = 0
#     for i in itertools.product(*a):
#         counter += 1
#         p = multiprocessing.Process(target=spawn, args=(counter,))
#         p.start()
#         p.join()


# def spawn(num):
#     print('Spawn # {}'.format(num))
#
# if __name__ == '__main__':
#     for i in range(10000):
#         p = multiprocessing.Process(target=spawn, args=(i,))
#         p.start()
