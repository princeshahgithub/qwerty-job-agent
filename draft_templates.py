"""Humanized HR email templates, one per resume category.

No em dashes or double dashes. Nothing is sent without Cherry's approval.
"""

TEMPLATES = {
    "ai_engineer": (
        "The role caught my attention because it matches the kind of work I have been doing and enjoying over the past year.",
        "I mostly work with Python, machine learning, and LLM APIs. One project I am proud of is OblivionX, an anomaly detection engine I built using Python and scikit-learn. I also made a WhatsApp AI assistant using LLM APIs, which taught me a lot about building practical AI tools.",
        "I would be glad to talk more about how I could contribute to your team.",
    ),
    "software_engineering": (
        "I have been building web applications for a while now, and this role feels like a good next step for me.",
        "I work with Python, Java, C++, JavaScript, React, and Node.js, and I am comfortable with REST APIs, SQL, and MongoDB. One of my projects, Expenso, is a finance tracker I built end to end using React, Node.js, MongoDB, and JWT authentication.",
        "I would be happy to discuss how I can contribute to your team.",
    ),
    "cybersecurity": (
        "Security is the field I chose as my minor, and it is where I want to build my career.",
        "Earlier this year, I interned at Hameer Tools Pvt. Ltd., where I worked on website security. I have hands-on practice with OWASP, VAPT, Kali Linux, Nmap, Burp Suite, and Metasploit, and I built a cryptographic file vault in C++ as a personal project.",
        "I would welcome a chance to talk about how I can support your security team.",
    ),
    "business_analyst": (
        "I enjoy the side of tech that is about understanding problems clearly before building solutions, which is why this role interests me.",
        "I have worked on requirement gathering, FRD and user story documentation, and gap analysis, and I am familiar with JIRA, Agile practices, and Power BI. I also built an EDA and predictive insights platform, which helped me get better at turning data into clear, useful findings.",
        "I would be glad to discuss how I can contribute to your team.",
    ),
    "qa_automation": (
        "I like finding the edge cases others miss, and testing is where that habit actually becomes useful.",
        "I have practice with manual, regression, and exploratory testing, writing test cases, API testing with Postman, and tracking issues in JIRA. I am also learning Selenium for test automation. Since I come from a development background, I understand how defects happen, not just how to report them.",
        "I would be happy to talk about how I can help your team ship more reliable software.",
    ),
    "business_development": (
        "I have always been comfortable talking to people and understanding what they need, and I want to put that to work in a business role.",
        "I have exposure to B2B sales support and lead generation, and I am familiar with HubSpot, Salesforce, and LinkedIn Sales Navigator. My technical background helps me pick up products quickly and explain their value in simple terms.",
        "I would welcome the opportunity to discuss how I can contribute to your team.",
    ),
}


def hr_email_draft(job, domain_id, sender_name):
    title = job.get("title", "the role")
    company = job.get("company", "your company")
    hook, proof, closing = TEMPLATES.get(domain_id, (
        "The role matches my background and the direction I want to grow in.",
        "My projects and coursework have given me practical, hands-on experience in this area.",
        "I would be glad to discuss how I can contribute to your team.",
    ))
    body = (
        "Respected HR Team,\n\n"
        f"I hope you are doing well. I am writing to apply for the {title} position at {company}. {hook}\n\n"
        "I am currently pursuing my B.Tech in Computer Science with a Cybersecurity Minor at Indus University, Ahmedabad. "
        f"{proof}\n\n"
        f"I have attached my resume for your review. {closing}\n\n"
        "Thank you for your time.\n\n"
        f"Best regards,\n{sender_name}\n"
        "B.Tech CSE (Cybersecurity Minor), Indus University, Ahmedabad\n"
        "LinkedIn: linkedin.com/in/princeashvinshah | GitHub: github.com/princeshahgithub"
    )
    return {
        "tailored_summary": proof,
        "matched_keywords": [],
        "email_subject": f"Application for {title}: {sender_name}",
        "email_body": body,
    }
