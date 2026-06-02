# from boto.s3.key import Key  # i think this may be the answer!!!
import os
import io
import boto3
import botocore
import time
from reportlab.lib.enums import TA_JUSTIFY, TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Image
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
import logging, sys


def pdf_cover_letter(cover_letter_components, version):
    # Initialize pdf layout

    if cover_letter_components:

        stream = io.BytesIO()

        company_file_name = cover_letter_components["company"].replace(" ", "")

        full_filename = company_file_name + "_cover_letter_" + str(version) + ".pdf"
        doc = SimpleDocTemplate(stream, pagesize=letter,
                                rightMargin=72, leftMargin=72,
                                topMargin=72, bottomMargin=18)
        Story = []

        styles = getSampleStyleSheet()

        styles.add(ParagraphStyle(name='Justify', alignment=TA_JUSTIFY))
        styles.add(ParagraphStyle(name='Center', alignment=TA_CENTER))
        styles.add(ParagraphStyle(name='Left', alignment=TA_LEFT))
        styles.add(ParagraphStyle(name='Right', alignment=TA_RIGHT))

        # Date
        ptext = '<font size=11>{}</font>'.format(str(time.strftime("%d/%m/%Y")))
        Story.append(Paragraph(ptext, styles["Normal"]))

        Story.append(Spacer(1, 12))

        # Contact + Company
        ptext = '<font size=11>{}</font>'.format(cover_letter_components["position_contact"])
        Story.append(Paragraph(ptext, styles["Normal"]))
        ptext = '<font size=11>{}</font>'.format(cover_letter_components["company"])
        Story.append(Paragraph(ptext, styles["Normal"]))

        Story.append(Spacer(1, 48))

        # Body

        ptext = '<font size=11>{}</font>'.format(cover_letter_components["addressee"])
        Story.append(Paragraph(ptext, styles["Normal"]))

        Story.append(Spacer(1, 12))

        # Paragraphs
        for i, v in enumerate(cover_letter_components["paragraphs"]):
            ptext = '<font size=11>{}</font>'.format(v)
            Story.append(Paragraph(ptext, styles["Normal"]))
            Story.append(Spacer(1, 12))

            # Extra points only added if a previous position is relevant to the position applied for.

            selected_accomplishments_dictionary = cover_letter_components["selected_accomplishments"]

            if selected_accomplishments_dictionary:

                if i == selected_accomplishments_dictionary["paragraph_index"]:

                    ptext = '<font size=11>{}</font>'.format(selected_accomplishments_dictionary["pre_points_line"])
                    Story.append(Paragraph(ptext, styles["Normal"]))

                    Story.append(Spacer(1, 12))

                    for i in selected_accomplishments_dictionary["list_of_accomplishments"]:
                        ptext = '<bullet>&bull;</bullet><font size=11>{}</font>'.format(i)
                        Story.append(Paragraph(ptext, styles["Bullet"]))

                    Story.append(Spacer(1, 12))

                else:
                    pass

            else:
                pass

        ptext = '<font size=11>{}</font>'.format(cover_letter_components["conclusion"])
        Story.append(Paragraph(ptext, styles["Normal"]))

        Story.append(Spacer(1, 12))

        ptext = '<font size=11>{}</font>'.format(cover_letter_components["sign_off"])
        Story.append(Paragraph(ptext, styles["Normal"]))

        Story.append(Spacer(1, 48))

        if cover_letter_components["candidate_name"]:

            ptext = '<font size=11>{}</font>'.format(cover_letter_components["candidate_name"])
            Story.append(Paragraph(ptext, styles["Normal"]))

            Story.append(Spacer(1, 12))

        else:
            pass

        # compile pdf
        doc.build(Story)

        # upload to s3
        s3 = boto3.resource('s3')
        bucket_name = 'jobassistanttests3pdfupload'

        try:
            stream.seek(0)
            s3.Bucket(bucket_name).put_object(Key=full_filename, Body=stream)
            stream.close()
        except Exception as e:
            print("FAIL")
            print(e)

        bucket_location = boto3.client('s3').get_bucket_location(Bucket=bucket_name)
        object_url = "https://s3-{0}.amazonaws.com/{1}/{2}".format(
            bucket_location['LocationConstraint'],
            bucket_name,
            full_filename)

    else:
        object_url = "The PDF for this application was unable to be generated. please try again!"
        logging.critical('Cover letter components dictionary is empty or None.')

    return object_url

# code for downloading:

# try:
#     s3.Bucket(bucket_name).download_file(filename, 'file2downloaded.pdf')
# except botocore.exceptions.ClientError as e:
#     if e.response['Error']['Code'] == "404":
#         print("The object does not exist.")
#     else:
#         raise
