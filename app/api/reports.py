from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from docxtpl import DocxTemplate, RichText
import os
import json
import io
from typing import Dict, Any

from app.api import deps

router = APIRouter()

def create_template_context(data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Transforms the simplified frontend JSON data into a context suitable for docxtpl.
    Handles checkboxes (☒/☐), text, numbers, and conditional block variables.
    """
    context = {}
    
    # Iterate through all keys in the simplified data
    for key, value in data.items():
        # Handle checkbox/radio type variables
        if key.endswith("_checked"):
            context[key] = "☒" if value else "☐"
            
            # Also set conditional block variables (e.g., q1_1_is_yes)
            if key.endswith("_yes_checked"):
                conditional_var_name = key.replace("_yes_checked", "_is_yes")
                context[conditional_var_name] = value
            elif key.endswith("_no_checked"):
                conditional_var_name = key.replace("_no_checked", "_is_no") # Fix: was _no_checked before
                context[conditional_var_name] = value
        # Handle text and number types directly
        else:
            context[key] = value if value is not None else ""
            
    return context


@router.post("/generate") # Remove response_class=FileResponse
def generate_report(
    *,
    db: Session = Depends(deps.get_db),
    report_in: Dict[str, Any], # Accepting simplified Dict
):
    """
    Receives simplified report data in JSON format, fills a .docx template,
    and streams the generated document directly.
    """
    template_path = "template.docx"
    # output_filename = "generated_report.docx" # No longer needed for saving to disk
    # output_path = os.path.join("generated_reports", output_filename) # No longer needed

    # Check if template exists
    if not os.path.exists(template_path):
        # Return a JSON error response instead of trying to stream a non-existent file
        return {"error": "Template file 'template.docx' not found in the project root."}
        
    doc = DocxTemplate(template_path)

    # Create context from the incoming simplified JSON data
    context = create_template_context(report_in)
    
    # Render the document
    doc.render(context)
    
    # Save the generated document to an in-memory buffer
    file_stream = io.BytesIO()
    doc.save(file_stream)
    file_stream.seek(0) # Reset stream position to the beginning
    
    # Return the generated file as a stream
    return StreamingResponse(
        file_stream,
        media_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        headers={'Content-Disposition': 'attachment; filename="generated_report.docx"'}
    )