import csv
import os
import boto3

s3 = boto3.resource('s3', region_name='us-west-2')
bucket = s3.Bucket('YOUR_S3_BUCKET')
specialist_question = bucket.Object('positions_lookup.csv')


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


def lookup_position(raw_position):
    reconciled_position = False

    if raw_position:

        with open('./jobassistant_coverletter/jobassistant_coverletter/job_application/resources/positions_lookup.csv') as csv_file:
            csv_reader = csv.reader(csv_file, delimiter=',')

            for row in csv_reader:

                if raw_position in row:

                    reconciled_position = row[1]
                    print("LOOK UP POSITION: ")
                    print(reconciled_position)

                else:
                    print("position not in lookup table")
                    pass
    else:
        pass

    return reconciled_position