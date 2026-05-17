def match_score(user_skills, job_skills):
    user = set(user_skills.lower().split(','))
    job = set(job_skills.lower().split(','))
    return round(len(user.intersection(job)) / len(job) * 100, 2)