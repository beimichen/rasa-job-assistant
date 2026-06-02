import datetime
import re
from slugify import slugify
import csv
from pprint import pprint

title_lnk = [["title", ""], ["link", ""]]
title_link_compiled = {x[0]:x[1] for x in title_lnk}

resource = [["resource_1", ""], ["resource_2", ""], ["resource_3", ""], ["resource_4", ""], ["resource_5", ""]]
resource_compiled = {x[0]:x[1] for x in resource}

resource_compiled["resource_1"] = title_link_compiled
resource_compiled["resource_2"] = title_link_compiled
resource_compiled["resource_3"] = title_link_compiled
resource_compiled["resource_4"] = title_link_compiled
resource_compiled["resource_5"] = title_link_compiled

skills = ['illustrator','cooking','painting','dancing']

final_dict = {"photoshop": resource_compiled}

for i in skills:
    final_dict[i] = resource_compiled

pprint(final_dict)