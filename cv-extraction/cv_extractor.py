import dash
from dash import dcc, html, Input, Output, State
import base64
import datetime
import io
import pdfplumber
import spacy
import re
import json
import os
import logging
from dash.exceptions import PreventUpdate

# Configure logging for the Dash app
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

# --- Load spaCy model for NLP ---
# You might need to download this spaCy model first if you haven't:
# python -m spacy download en_core_web_sm
try:
    nlp = spacy.load("en_core_web_sm")
    logging.info("spaCy model 'en_core_web_sm' loaded successfully.")
except OSError:
    logging.error("spaCy model 'en_core_web_sm' not found. Please run: python -m spacy download en_core_web_sm")
    # In a Dash app, we don't sys.exit() directly, but the app won't function
    # You might want to display an error message on the UI if this happens in production
    nlp = None # Set nlp to None to indicate failure
except Exception as e:
    logging.error(f"Error loading spaCy model: {e}")
    nlp = None

# --- Helper Functions (from previous standalone script) ---
def extract_text_from_pdf(file_content_path):
    """
    Extracts all selectable text content from a given PDF file using pdfplumber.
    Args:
        file_content_path (str): The path to the PDF file (temporary file).
    Returns:
        str: The extracted text from the PDF.
    """
    text = ""
    try:
        # Added x_tolerance for better handling of text columns/spacing
        with pdfplumber.open(file_content_path) as pdf:
            for page in pdf.pages:
                page_text = page.extract_text(x_tolerance=2)
                if page_text:
                    text += page_text + "\n" # Add newline for separation between pages
    except Exception as e:
        logging.error(f"Error extracting text from PDF with pdfplumber: {e}")
        return ""

    if not text.strip():
        logging.warning("No significant text extracted by pdfplumber. This might be a scanned PDF (image-based).")
        logging.warning("For scanned PDFs, Optical Character Recognition (OCR) is required.")
        logging.warning("You would typically use a library like 'pytesseract' for OCR, along with the Tesseract-OCR engine.")
        # OCR integration would go here if implemented
    return text

def extract_structured_data(resume_text):
    """
    Extracts structured information from raw resume text using spaCy and improved regex/heuristics.
    Args:
        resume_text (str): The raw text content of the resume.
    Returns:
        dict: A dictionary containing structured resume data.
    """
    if nlp is None:
        return {"error": "NLP model not loaded. Cannot process CV."}

    doc = nlp(resume_text)

    data = {
        "personalInfo": {"name": None, "email": None, "phone": None, "linkedin": None, "github": None, "summary": None},
        "experience": [],
        "education": [],
        "skills": {
            "programmingLanguages": [],
            "frameworksLibraries": [],
            "dataAnalysisML": [],
            "databases": [],
            "devOpsTools": [],
            "cloudPlatforms": [],
            "otherTools": [],
            "operatingSystems": []
        },
        "projects": [],
        "certifications": [],
        "languages": [],
        "interests": []
    }

    # --- 1. Extract Personal Info ---
    # Name: Prioritize PERSON entity at the beginning of the document or first significant name
    name_candidates = [ent.text for ent in doc.ents if ent.label_ == "PERSON" and len(ent.text.split()) >= 2]
    if name_candidates:
        # Heuristic: Take the first multi-word PERSON entity or the one near the start
        data["personalInfo"]["name"] = name_candidates[0]
        # Further refine: try to get the very first line if it's a name
        first_line = resume_text.split('\n')[0].strip()
        if nlp(first_line).ents and nlp(first_line).ents[0].label_ == "PERSON":
            data["personalInfo"]["name"] = nlp(first_line).ents[0].text

    # Email: More robust regex
    email_match = re.search(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}", resume_text)
    if email_match:
        data["personalInfo"]["email"] = email_match.group(0)

    # Phone: More robust regex for various formats, including international
    phone_match = re.search(r"(\+?\d{1,4}[-.\s]?)?(\(?\d{2,4}\)?[-.\s]?)?\d{3,4}[-.\s]?\d{4,}", resume_text)
    if phone_match:
        data["personalInfo"]["phone"] = phone_match.group(0)

    # LinkedIn: Regex for common LinkedIn URL patterns
    linkedin_match = re.search(r"(linkedin\.com/in/[\w-]+(?:/[a-zA-Z0-9_-]+)*)", resume_text, re.IGNORECASE)
    if linkedin_match:
        data["personalInfo"]["linkedin"] = linkedin_match.group(1)

    # GitHub: Regex for common GitHub URL patterns
    github_match = re.search(r"(github\.com/[\w-]+(?:/[\w-]+)*)", resume_text, re.IGNORECASE)
    if github_match:
        data["personalInfo"]["github"] = github_match.group(1)

    # Summary: Heuristic to find a summary/profile section
    lines = resume_text.split('\n')
    summary_keywords = ["summary", "profile", "objective", "about me", "professional summary"]
    summary_lines = []
    in_summary_section = False

    for line in lines:
        stripped_line = line.strip()
        if not stripped_line:
            continue

        # Check for section headers (more flexible)
        is_section_header = bool(re.match(r"^(?:EXPERIENCE|EDUCATION|SKILLS|PROJECTS|CERTIFICATIONS|LANGUAGES|INTERESTS|AWARDS)\b", stripped_line, re.IGNORECASE) and len(stripped_line.split()) < 5)

        if any(keyword in stripped_line.lower() for keyword in summary_keywords) and len(stripped_line.split()) < 5:
            in_summary_section = True
            continue # Skip the header itself

        if in_summary_section:
            if is_section_header or stripped_line.isupper() and len(stripped_line.split()) < 5: # End of summary
                in_summary_section = False
                break
            if len(stripped_line) > 20: # Ensure it's not just a short line
                summary_lines.append(stripped_line)

    if summary_lines:
        data["personalInfo"]["summary"] = " ".join(summary_lines).strip()
    else:
        # Fallback: if no clear summary section, take the first few non-header lines after contact info
        potential_summary = []
        capture_summary = False
        for line in lines:
            line = line.strip()
            if not line:
                continue

            # Start capturing after contact info is likely done
            if not capture_summary and (data["personalInfo"]["email"] in line or data["personalInfo"]["phone"] in line or data["personalInfo"]["linkedin"] in line or data["personalInfo"]["github"] in line):
                capture_summary = True
                continue

            if capture_summary:
                # Avoid lines that look like headers or contact info
                if len(line.split()) < 3 or any(k in line.lower() for k in ["email", "phone", "linkedin", "github", "experience", "education", "skills"]):
                    break # Stop if a new section or contact info is detected
                potential_summary.append(line)
                if len(" ".join(potential_summary)) > 300: # Stop after a reasonable length
                    break
        if potential_summary:
            data["personalInfo"]["summary"] = " ".join(potential_summary).strip()


    # --- 2. Extract other sections using rule-based parsing with improved heuristics ---
    current_section = None
    section_map = {
        "experience": "experience",
        "work experience": "experience",
        "professional experience": "experience",
        "education": "education",
        "academic background": "education",
        "skills": "skills",
        "technical skills": "skills",
        "projects": "projects",
        "personal projects": "projects",
        "certifications": "certifications",
        "awards & certifications": "certifications",
        "languages": "languages",
        "interests": "interests",
        "hobbies": "interests"
    }

    # Date regex for experience/education (more comprehensive)
    month_names = r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec|January|February|March|April|May|June|July|August|September|October|November|December)"
    # Matches 'Month YYYY', 'YYYY', 'Month YYYY - Month YYYY', 'YYYY - YYYY', 'Month YYYY - Present' etc.
    date_pattern_range = r"\b(?:" + month_names + r"[\s.-]?)?\d{4}\s*[-–—]\s*(?:" + month_names + r"[\s.-]?)?(?:\d{4}|Present|Current|Till Date|Present Date)\b"
    single_year_pattern = r"\b\d{4}\b"

    # Iterate through lines to identify sections and extract data
    for i, line in enumerate(lines):
        line = line.strip()
        if not line:
            continue

        # Check for section headers (more robust detection)
        found_section_header = False
        for header_keyword, section_name in section_map.items():
            # Use regex for flexible header matching, e.g., "SKILLS", "Technical Skills"
            # Matches exact header, possibly with extra space or newline
            if re.match(r"^\s*" + re.escape(header_keyword) + r"\s*$", line, re.IGNORECASE) or \
               re.match(r"^\s*" + re.escape(header_keyword) + r"\s*(\n|$)", line, re.IGNORECASE):
                current_section = section_name
                logging.info(f"Detected section: {current_section}")
                found_section_header = True
                break

        if found_section_header:
            continue

        # Process content based on the current section
        if current_section == "experience":
            # Look for a line containing a date range, which often indicates a new experience entry
            date_range_match = re.search(date_pattern_range, line, re.IGNORECASE)

            if date_range_match:
                duration = date_range_match.group(0).strip()
                # Remove duration from the line to parse title/company
                title_company_part = line.replace(duration, '').strip()

                company = None
                title = None

                # Heuristic: Try to find common delimiters like '-', '|', ','
                if ' - ' in title_company_part:
                    parts = title_company_part.split(' - ')
                    if len(parts) >= 2:
                        title = parts[0].strip()
                        company = parts[1].strip()
                elif ' | ' in title_company_part:
                    parts = title_company_part.split(' | ')
                    if len(parts) >= 2:
                        title = parts[0].strip()
                        company = parts[1].strip()
                elif ', ' in title_company_part:
                    parts = title_company_part.split(', ')
                    if len(parts) >= 2:
                        # Common: Company, Title OR Title, Company
                        # Prioritize longer as title, or ORG as company
                        doc_tc = nlp(title_company_part)
                        org_ents = [ent.text for ent in doc_tc.ents if ent.label_ == "ORG"]
                        if org_ents:
                            company = org_ents[0]
                            remaining = title_company_part.replace(company, '').strip(', ').strip()
                            title = remaining
                        else: # Fallback: assume first part is title, second is company
                            title = parts[0]
                            company = parts[1]
                else: # Fallback: no clear delimiters, try spaCy entities or simple split
                    doc_tc = nlp(title_company_part)
                    org_ents = [ent.text for ent in doc_tc.ents if ent.label_ == "ORG"]
                    if org_ents:
                        company = org_ents[0]
                        # Assume rest is title if short
                        title = title_company_part.replace(company, '').strip()
                        if len(title.split()) > 7: # If remaining is too long, might be full desc
                            title = None
                    else:
                        # If single line without clear company/title, take the whole thing as title
                        title = title_company_part

                data["experience"].append({
                    "title": title or title_company_part, # Use full part as title if no specific title found
                    "company": company,
                    "duration": duration,
                    "description": []
                })
            elif data["experience"] and (line.startswith('-') or line.startswith('•') or len(line.split()) > 5):
                # Add bullet points or descriptive lines to the last experience entry
                data["experience"][-1]["description"].append(line)


        elif current_section == "education":
            # Look for degree, university, and year
            # Heuristic: Line containing a year and keywords like "University", "Bachelor", "Master"
            detected_year_match = re.search(single_year_pattern, line) or re.search(date_pattern_range, line)
            detected_year = detected_year_match.group(0) if detected_year_match else None

            if detected_year and any(word in line.lower() for word in ["bachelor", "master", "phd", "university", "college", "institute", "school", "degree", "diploma"]):

                degree = None
                university = None

                # Try to extract university first (often an ORG)
                doc_edu = nlp(line)
                org_ents = [ent.text for ent in doc_edu.ents if ent.label_ == "ORG"]
                if org_ents:
                    # Take the longest or most prominent ORG as university
                    university = max(org_ents, key=len)
                    line_without_uni = line.replace(university, '').strip()
                else:
                    line_without_uni = line.strip()

                # Then look for degree keywords
                degree_keywords = ["bachelor", "master", "phd", "associate", "diploma", "degree", "science", "arts"]
                # Look for longest match
                for kw in sorted(degree_keywords, key=len, reverse=True):
                    if kw in line_without_uni.lower():
                        # Simple extraction around keyword for now
                        degree_match = re.search(r"(\b\w*\s*"+re.escape(kw)+r"\s*\w*\b)", line_without_uni, re.IGNORECASE)
                        if degree_match:
                            degree = degree_match.group(1).strip()
                            break

                # Fallback: if not found by keywords, try to parse from remaining parts
                if not degree:
                    # Split by common delimiters and take first part as degree if it looks like one
                    parts = re.split(r'[,|]\s*', line_without_uni.replace(detected_year or '', '').strip())
                    parts = [p.strip() for p in parts if p.strip()]
                    if parts and len(parts[0].split()) < 10: # If first part is not too long, assume degree
                        degree = parts[0]

                # Final check for university if still None
                if not university and line_without_uni and len(line_without_uni.split()) < 15: # If line is short, might be uni
                     university = line_without_uni.replace(degree or '', '').replace(detected_year or '', '').strip()


                data["education"].append({
                    "degree": degree or line.replace(detected_year or '', '').strip(), # Use full line without year if degree not specific
                    "university": university,
                    "year": detected_year
                })


        elif current_section == "skills":
            # Improved skill categorization with more keywords and categories
            skill_categories = {
                "programmingLanguages": ["python", "java", "javascript", "c++", "c#", "go", "ruby", "php", "swift", "kotlin", "typescript", "matlab", "r", "shell", "bash", "sql"],
                "frameworksLibraries": ["react", "angular", "vue", "html", "css", "tailwind", "bootstrap", "jquery", "node", "express", "django", "flask", "spring boot", "rails", "asp.net", "redux", "next.js", "nest.js", "pytorch", "tensorflow", "scikit-learn", "keras", "opencv"],
                "dataAnalysisML": ["machine learning", "deep learning", "data analysis", "data visualization", "predictive modeling", "statistical analysis", "nlp", "natural language processing", "computer vision", "time series", "feature engineering", "model deployment", "mlo", "azure ml", "mlflow", "pandas", "numpy", "matplotlib", "seaborn", "plotly", "dashboard"],
                "databases": ["mongo", "mysql", "postgresql", "sql server", "oracle", "cassandra", "redis", "dynamodb", "mongodb", "sqlite", "nosql", "database management"],
                "devOpsTools": ["git", "docker", "kubernetes", "jenkins", "gitlab ci", "github actions", "terraform", "ansible", "maven", "gradle", "jira", "confluence", "trello", "scrum", "agile", "ci/cd"],
                "cloudPlatforms": ["aws", "azure", "google cloud", "gcp", "heroku", "netlify", "firebase", "digitalocean", "vpc"],
                "otherTools": ["vscode", "jupyter", "excel", "powerpoint", "word", "photoshop", "figma", "tableau", "power bi", "ssis", "ssrs", "graphic design", "web design"],
                "operatingSystems": ["windows", "linux", "macos", "unix", "ubuntu", "centos"]
            }

            # Split by commas, semicolons, newlines, or common separators within a line
            skills_raw = re.split(r'[,;]\s*|[\n]\s*|\s{2,}|\s*\|\s*', line)
            skills = [s.strip() for s in skills_raw if s.strip() and len(s.strip()) > 1] # Filter out very short or empty strings

            for skill in skills:
                skill_lower = skill.lower()
                assigned = False
                for category, keywords in skill_categories.items():
                    if any(k in skill_lower for k in keywords) or skill_lower in [k.lower() for k in keywords]:
                        if skill not in data["skills"][category]:
                            data["skills"][category].append(skill)
                        assigned = True
                        break
                # If not assigned to a specific category, add to 'otherTools' as a fallback
                if not assigned:
                    if skill not in data["skills"]["otherTools"]:
                        data["skills"]["otherTools"].append(skill)

        elif current_section == "projects":
            # Look for project name followed by a description, potentially a link
            # Project Name: Description... (Optional Link)
            # Can be multiple lines for description

            # Heuristic: Start of a new project often has a bolded name or a clear separator
            # Look for lines that end with a colon or look like a title, or a line starting with a capital letter
            project_title_match = re.match(r"(.+?):?\s*$", line)
            # Also consider lines that are capitalized and relatively short as potential titles
            if project_title_match and len(line.split()) < 10 or (line[0].isupper() and len(line.split()) < 7 and not re.search(r'\d{4}', line)):
                project_name = project_title_match.group(1).strip() if project_title_match else line.strip()
                data["projects"].append({"name": project_name, "description": [], "link": None})
            elif data["projects"] and (line.startswith('-') or line.startswith('•') or len(line.split()) > 5):
                # Add description lines to the last project
                data["projects"][-1]["description"].append(line)
                # Check for links within the description
                link_match = re.search(r"(https?://\S+)", line, re.IGNORECASE)
                if link_match:
                    data["projects"][-1]["link"] = link_match.group(0)
                    # Remove link from description if found
                    data["projects"][-1]["description"][-1] = data["projects"][-1]["description"][-1].replace(link_match.group(0), '').strip()


        elif current_section == "certifications":
            # Capture individual lines as certifications
            if line and len(line) > 5 and not line.lower().startswith("certifications"):
                data["certifications"].append(line)

        elif current_section == "languages":
            # Split by commas, semicolons, or common separators
            languages_list = re.split(r'[,;]\s*|\s{2,}', line)
            for lang in languages_list:
                lang = lang.strip()
                if lang and len(lang) > 1 and lang not in data["languages"]:
                    data["languages"].append(lang)

        elif current_section == "interests":
            # Split by commas, semicolons, or common separators
            interests_list = re.split(r'[,;]\s*|\s{2,}', line)
            for interest in interests_list:
                interest = interest.strip()
                if interest and len(interest) > 1 and interest not in data["interests"]:
                    data["interests"].append(interest)

    # Finalize projects descriptions
    for project in data["projects"]:
        project["description"] = " ".join(project["description"]).strip()

    return data


# --- Dash Application Setup ---
app = dash.Dash(__name__)

app.layout = html.Div(style={'fontFamily': 'Inter, sans-serif', 'backgroundColor': '#f0f4f8', 'minHeight': '100vh', 'padding': '20px'}, children=[
    html.H1("Intelligent CV Extractor", style={'textAlign': 'center', 'color': '#2c3e50', 'marginBottom': '30px'}),

    html.Div(style={'maxWidth': '800px', 'margin': '0 auto', 'backgroundColor': '#ffffff', 'padding': '30px', 'borderRadius': '12px', 'boxShadow': '0 4px 20px rgba(0,0,0,0.08)'}, children=[
        dcc.Upload(
            id='upload-data',
            children=html.Div([
                'Drag and Drop or ',
                html.A('Select a PDF File', style={'color': '#3498db', 'fontWeight': 'bold'})
            ]),
            style={
                'width': '100%', 'height': '60px', 'lineHeight': '60px',
                'borderWidth': '2px', 'borderStyle': 'dashed', 'borderRadius': '8px',
                'textAlign': 'center', 'margin': '20px 0', 'cursor': 'pointer',
                'borderColor': '#a0aec0', 'color': '#4a5568', 'fontSize': '1.1em'
            },
            multiple=False # Allow only one file upload
        ),
        html.Div(id='output-filename', style={'textAlign': 'center', 'marginBottom': '20px', 'color': '#2d3748'}),

        dcc.Loading(
            id="loading-output",
            type="circle",
            children=html.Div(id='output-data-upload')
        )
    ])
])

# --- Callbacks ---
@app.callback(
    Output('output-filename', 'children'),
    Output('output-data-upload', 'children'),
    Input('upload-data', 'contents'),
    State('upload-data', 'filename'),
    State('upload-data', 'last_modified')
)
def upload_file(list_of_contents, list_of_names, list_of_dates):
    """
    Handles file upload, decodes the PDF, extracts text, and processes with NLP.
    """
    if list_of_contents is not None:
        filename = list_of_names
        content_type, content_string = list_of_contents.split(',')

        if 'pdf' not in content_type:
            return html.Div(f'Error: {filename} is not a PDF file. Please upload a PDF.', style={'color': 'red'}), html.Div()

        try:
            # Decode base64 content
            decoded = base64.b64decode(content_string)

            # Save to a temporary file for pdfplumber
            # Use a more robust temporary file naming (e.g., with current timestamp)
            temp_file_name = f"temp_cv_{datetime.datetime.now().strftime('%Y%m%d%H%M%S%f')}_{filename}"
            # Use os.path.join for cross-platform compatibility
            temp_file_path = os.path.join("/tmp", temp_file_name) if os.name == 'posix' else os.path.join(os.getcwd(), temp_file_name)

            with open(temp_file_path, "wb") as f:
                f.write(decoded)

            logging.info(f"PDF saved temporarily to {temp_file_path}")

            # Extract text from PDF
            resume_text = extract_text_from_pdf(temp_file_path)

            # Clean up the temporary file
            os.remove(temp_file_path)
            logging.info(f"Temporary file {temp_file_path} removed.")

            if not resume_text.strip():
                return html.Div(f'Error: Could not extract readable text from {filename}. It might be a scanned document. OCR integration is needed for such cases.', style={'color': 'red'}), html.Div()

            # Extract structured data using NLP
            logging.info("Extracting structured data using improved NLP...")
            extracted_data = extract_structured_data(resume_text)

            if "error" in extracted_data:
                return html.Div(f'Error: {extracted_data["error"]}', style={'color': 'red'}), html.Div()

            logging.info("Structured data extracted successfully.")

            # Render the extracted data
            return html.Div(f'File uploaded: {filename} (Last modified: {datetime.datetime.fromtimestamp(list_of_dates)})'), render_extracted_data(extracted_data)

        except Exception as e:
            logging.error(f"Error processing file {filename}: {e}", exc_info=True)
            return html.Div(f'There was an error processing your file: {e}', style={'color': 'red'}), html.Div()
    return html.Div(), html.Div()

def render_extracted_data(data):
    """
    Renders the extracted structured data into Dash HTML components.
    """
    if not data:
        return html.Div("No data extracted or an error occurred.")

    def render_section(title, content, icon_svg):
        return html.Div(style={'backgroundColor': '#e8f0f7', 'padding': '20px', 'borderRadius': '8px', 'marginBottom': '20px', 'boxShadow': '0 2px 8px rgba(0,0,0,0.05)'}, children=[
            html.H3(style={'fontSize': '1.5em', 'fontWeight': 'bold', 'marginBottom': '15px', 'color': '#2c3e50', 'display': 'flex', 'alignItems': 'center'}, children=[
                html.Span(icon_svg, style={'marginRight': '10px', 'color': '#3498db'}),
                title
            ]),
            content
        ])

    personal_info_content = html.Div([
        html.P(html.Strong("Name: "), data["personalInfo"].get("name", "N/A")),
        html.P(html.Strong("Email: "), data["personalInfo"].get("email", "N/A")),
        html.P(html.Strong("Phone: "), data["personalInfo"].get("phone", "N/A")),
        # Fix: Wrap multiple children in a list for html.P
        html.P([
            html.Strong("LinkedIn: "),
            html.A(data["personalInfo"].get("linkedin", "N/A"), href=f"https://{data['personalInfo']['linkedin']}" if data["personalInfo"].get("linkedin") else "#", target="_blank")
        ]),
        # Added GitHub rendering
        html.P([
            html.Strong("GitHub: "),
            html.A(data["personalInfo"].get("github", "N/A"), href=f"https://{data['personalInfo']['github']}" if data["personalInfo"].get("github") else "#", target="_blank")
        ]),
        html.P(html.Strong("Summary: "), data["personalInfo"].get("summary", "N/A"), style={'marginTop': '10px', 'lineHeight': '1.6'})
    ])

    experience_content = html.Div([
        html.Div([
            html.H4(html.Strong(job.get("title", "N/A")), style={'fontSize': '1.2em', 'marginBottom': '5px', 'color': '#34495e'}),
            html.P(f"{job.get('company', 'N/A')} | {job.get('duration', 'N/A')}", style={'fontSize': '0.9em', 'color': '#7f8c8d'}),
            # Filter out empty descriptions before rendering
            html.Ul([html.Li(desc) for desc in job.get("description", []) if desc.strip()], style={'listStyleType': 'disc', 'marginLeft': '20px', 'marginTop': '5px'})
        ], style={'marginBottom': '15px', 'paddingBottom': '15px', 'borderBottom': '1px solid #ecf0f1'}) for job in data.get("experience", [])
    ]) if data.get("experience") else html.P("No experience information found.")

    education_content = html.Div([
        html.Div([
            html.H4(html.Strong(edu.get("degree", "N/A")), style={'fontSize': '1.2em', 'marginBottom': '5px', 'color': '#34495e'}),
            html.P(f"{edu.get('university', 'N/A')} | {edu.get('year', 'N/A')}", style={'fontSize': '0.9em', 'color': '#7f8c8d'})
        ], style={'marginBottom': '15px', 'paddingBottom': '15px', 'borderBottom': '1px solid #ecf0f1'}) for edu in data.get("education", [])
    ]) if data.get("education") else html.P("No education information found.")

    skills_content = html.Div([
        html.Div([
            html.Strong(f"{category.replace('programmingLanguages', 'Programming Languages').replace('frameworksLibraries', 'Frameworks/Libraries').replace('dataAnalysisML', 'Data Analysis & ML').replace('devOpsTools', 'DevOps & Tools').replace('cloudPlatforms', 'Cloud Platforms').replace('otherTools', 'Other Tools').replace('operatingSystems', 'Operating Systems').capitalize()}: "),
            html.Div([
                html.Span(skill, style={'display': 'inline-block', 'backgroundColor': '#d1e7dd', 'color': '#28a745', 'padding': '5px 10px', 'borderRadius': '5px', 'marginRight': '8px', 'marginBottom': '8px', 'fontSize': '0.9em'})
                for skill in skills_list
            ], style={'marginTop': '5px'})
        ], style={'marginBottom': '10px'}) for category, skills_list in data.get("skills", {}).items() if skills_list
    ]) if any(data.get("skills", {}).values()) else html.P("No skills information found.")

    projects_content = html.Div([
        html.Div([
            html.H4(html.Strong(proj.get("name", "N/A")), style={'fontSize': '1.2em', 'marginBottom': '5px', 'color': '#34495e'}),
            html.P(proj.get("description", "N/A"), style={'fontSize': '0.9em', 'color': '#7f8c8d'}),
            # Fix: Ensure html.P children are correctly handled even if link is optional
            html.P(
                [
                    html.Strong("Link: "),
                    html.A(
                        proj.get("link", "N/A"),
                        href=proj.get("link", "#") if proj.get("link") else "#",
                        target="_blank"
                    )
                ] if proj.get("link") else "N/A",
                style={'fontSize': '0.9em', 'marginTop': '5px'}
            )
        ], style={'marginBottom': '15px', 'paddingBottom': '15px', 'borderBottom': '1px solid #ecf0f1'}) for proj in data.get("projects", [])
    ]) if data.get("projects") else html.P("No projects information found.")

    certifications_content = html.Ul([html.Li(cert) for cert in data.get("certifications", [])], style={'listStyleType': 'disc', 'marginLeft': '20px'}) \
        if data.get("certifications") else html.P("No certifications found.")

    languages_content = html.Div([
        html.Span(lang, style={'display': 'inline-block', 'backgroundColor': '#d1e7dd', 'color': '#28a745', 'padding': '5px 10px', 'borderRadius': '5px', 'marginRight': '8px', 'marginBottom': '8px', 'fontSize': '0.9em'})
        for lang in data.get("languages", [])
    ]) if data.get("languages") else html.P("No languages found.")


    interests_content = html.Div([
        html.Span(interest, style={'display': 'inline-block', 'backgroundColor': '#f8f9fa', 'color': '#6c757d', 'padding': '5px 10px', 'borderRadius': '5px', 'marginRight': '8px', 'marginBottom': '8px', 'fontSize': '0.9em'})
        for interest in data.get("interests", [])
    ]) if data.get("interests") else html.P("No interests found.")


    return html.Div([
        html.H2("Extracted CV Information", style={'textAlign': 'center', 'color': '#2c3e50', 'marginTop': '30px', 'marginBottom': '20px'}),
        render_section("Personal Information", personal_info_content, html.Img(src="https://placehold.co/24x24/3498db/ffffff?text=👤")),
        render_section("Experience", experience_content, html.Img(src="https://placehold.co/24x24/27ae60/ffffff?text=💼")),
        render_section("Education", education_content, html.Img(src="https://placehold.co/24x24/9b59b6/ffffff?text=🎓")),
        render_section("Skills", skills_content, html.Img(src="https://placehold.co/24x24/f39c12/ffffff?text=💡")),
        render_section("Projects", projects_content, html.Img(src="https://placehold.co/24x24/e74c3c/ffffff?text=🚀")),
        render_section("Certifications", certifications_content, html.Img(src="https://placehold.co/24x24/1abc9c/ffffff?text=🏆")),
        render_section("Languages", languages_content, html.Img(src="https://placehold.co/24x24/e67e22/ffffff?text=🗣️")),
        render_section("Interests", interests_content, html.Img(src="https://placehold.co/24x24/7f8c8d/ffffff?text=❤️")),
    ])


if __name__ == '__main__':
    app.run(debug=True)
