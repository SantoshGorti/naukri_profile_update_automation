#!/usr/bin/env python3
"""
Email Digest Generator - Sends 12-hour automation reports via email.
Runs at 12:00 AM and 12:00 PM to summarize the past 12 hours of profile updates.

Displays:
- Last 5 execution updates (date, time, status, headline)
- Summary statistics (total, success, partial, failure)
- Success rate percentage
"""

import json
import smtplib
import logging
from datetime import datetime, timedelta
from pathlib import Path
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from dotenv import load_dotenv
import os

# Load environment variables
load_dotenv()

# Configuration
EXECUTION_LOG_FILE = Path(__file__).parent / "logs" / "execution_log.json"
RECIPIENT_EMAIL = os.getenv("DIGEST_RECIPIENT_EMAIL", "devstack.sg@gmail.com")
SENDER_EMAIL = os.getenv("EMAIL_ADDRESS", "naukri-automation@gmail.com")
SENDER_PASSWORD = os.getenv("EMAIL_PASSWORD")

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


class EmailDigestGenerator:
    """Generates and sends 12-hour execution digest emails."""

    def __init__(self):
        """Initialize the email digest generator."""
        self.execution_log_file = EXECUTION_LOG_FILE
        self.sender_email = SENDER_EMAIL
        self.sender_password = SENDER_PASSWORD
        self.recipient_email = RECIPIENT_EMAIL

    def load_executions(self):
        """Load all execution records from JSON log."""
        try:
            if not self.execution_log_file.exists():
                logger.warning("Execution log file not found")
                return []

            with open(self.execution_log_file, "r") as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"Error loading execution log: {str(e)}")
            return []

    def get_last_12_hours_executions(self):
        """Get all executions from the last 12 hours."""
        all_executions = self.load_executions()
        if not all_executions:
            return []

        # Calculate 12 hours ago
        now = datetime.now()
        twelve_hours_ago = now - timedelta(hours=12)

        # Filter executions within last 12 hours
        recent_executions = []
        for execution in all_executions:
            try:
                exec_time = datetime.fromisoformat(execution["timestamp"])
                if exec_time >= twelve_hours_ago:
                    recent_executions.append(execution)
            except (KeyError, ValueError):
                continue

        # Sort by timestamp descending (newest first)
        return sorted(
            recent_executions,
            key=lambda x: x.get("timestamp", ""),
            reverse=True
        )

    def calculate_statistics(self, executions):
        """Calculate statistics from executions."""
        if not executions:
            return {
                "total": 0,
                "successful": 0,
                "failed": 0,
                "partial": 0,
                "success_rate": 0.0,
            }

        total = len(executions)
        successful = sum(1 for e in executions if e.get("status") == "SUCCESS")
        failed = sum(1 for e in executions if e.get("status") == "FAILURE")
        partial = sum(1 for e in executions if e.get("status") == "PARTIAL_SUCCESS")

        return {
            "total": total,
            "successful": successful,
            "failed": failed,
            "partial": partial,
            "success_rate": (successful / total * 100) if total > 0 else 0.0,
        }

    def format_datetime(self, iso_string):
        """Convert ISO timestamp to readable format without microseconds."""
        try:
            dt = datetime.fromisoformat(iso_string)
            return dt.strftime("%Y-%m-%d %H:%M:%S")
        except (ValueError, TypeError):
            return iso_string

    def format_status_badge(self, status):
        """Return HTML status badge with appropriate styling."""
        status_str = str(status).upper()
        
        if status_str == "SUCCESS":
            color = "#28a745"
            badge = "✓ SUCCESS"
        elif status_str == "PARTIAL_SUCCESS":
            color = "#ffc107"
            badge = "⚠ PARTIAL"
        elif status_str == "FAILURE":
            color = "#dc3545"
            badge = "✗ FAILURE"
        else:
            color = "#6c757d"
            badge = f"? {status_str}"
        
        return f'<span style="background-color: {color}; color: white; padding: 4px 8px; border-radius: 3px; font-weight: bold; display: inline-block; min-width: 90px; text-align: center;">{badge}</span>'

    def format_headline(self, headline, max_length=65):
        """Format headline for display."""
        if not headline:
            return "(No headline)"
        
        headline_str = str(headline).strip()
        if len(headline_str) > max_length:
            return headline_str[:max_length] + "..."
        return headline_str

    def generate_last_5_table(self, executions):
        """Generate HTML table for last 5 executions."""
        # Get last 5 executions
        last_5 = executions[:5] if len(executions) >= 5 else executions
        
        rows = []
        for execution in last_5:
            timestamp = execution.get("timestamp", "Unknown")
            status = execution.get("status", "UNKNOWN")
            headline = execution.get("headline", "")
            
            date_time = self.format_datetime(timestamp)
            status_badge = self.format_status_badge(status)
            headline_display = self.format_headline(headline)
            
            row = f"""
            <tr>
                <td style="padding: 10px; border-bottom: 1px solid #e0e0e0; white-space: nowrap;">{date_time}</td>
                <td style="padding: 10px; border-bottom: 1px solid #e0e0e0;">{status_badge}</td>
                <td style="padding: 10px; border-bottom: 1px solid #e0e0e0;">{headline_display}</td>
            </tr>
            """
            rows.append(row)
        
        return "".join(rows)

    def generate_html_report(self, executions, stats, period_label):
        """Generate HTML email report."""
        # Get color for success rate
        success_rate = stats["success_rate"]
        if success_rate >= 80:
            rate_color = "#28a745"
        elif success_rate >= 60:
            rate_color = "#ffc107"
        else:
            rate_color = "#dc3545"

        # Generate execution rows
        execution_rows = self.generate_last_5_table(executions)

        html = f"""
<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <style>
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Oxygen, Ubuntu, Cantarell, sans-serif;
            line-height: 1.6;
            color: #333;
            background-color: #f5f5f5;
            margin: 0;
            padding: 0;
        }}
        .container {{
            max-width: 900px;
            margin: 0 auto;
            background-color: white;
            padding: 30px;
            border-radius: 8px;
            box-shadow: 0 2px 8px rgba(0,0,0,0.1);
        }}
        .header {{
            text-align: center;
            border-bottom: 3px solid #007bff;
            padding-bottom: 20px;
            margin-bottom: 25px;
        }}
        h1 {{
            color: #007bff;
            margin: 0 0 5px 0;
            font-size: 28px;
        }}
        .period {{
            color: #666;
            font-size: 14px;
        }}
        .stats {{
            display: grid;
            grid-template-columns: repeat(4, 1fr);
            gap: 15px;
            margin-bottom: 30px;
        }}
        .stat-box {{
            background-color: #f8f9fa;
            padding: 15px;
            border-radius: 6px;
            text-align: center;
            border-left: 4px solid #007bff;
        }}
        .stat-label {{
            font-size: 11px;
            color: #666;
            text-transform: uppercase;
            letter-spacing: 0.5px;
            margin-bottom: 8px;
            font-weight: 600;
        }}
        .stat-value {{
            font-size: 28px;
            font-weight: bold;
            color: #333;
        }}
        .stat-value.rate {{
            color: {rate_color};
        }}
        .section-title {{
            font-size: 16px;
            font-weight: bold;
            color: #333;
            margin-top: 25px;
            margin-bottom: 15px;
            border-bottom: 2px solid #e0e0e0;
            padding-bottom: 8px;
        }}
        table {{
            width: 100%;
            border-collapse: collapse;
            margin-bottom: 20px;
        }}
        th {{
            background-color: #007bff;
            color: white;
            padding: 12px;
            text-align: left;
            font-weight: 600;
            font-size: 13px;
        }}
        td {{
            padding: 10px;
        }}
        .footer {{
            text-align: center;
            padding-top: 20px;
            border-top: 1px solid #e0e0e0;
            color: #666;
            font-size: 12px;
            margin-top: 20px;
        }}
        @media (max-width: 600px) {{
            .container {{
                padding: 15px;
            }}
            .stats {{
                grid-template-columns: repeat(2, 1fr);
            }}
            table {{
                font-size: 12px;
            }}
        }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>Naukri Automation Digest</h1>
            <div class="period">{period_label}</div>
        </div>

        <div class="stats">
            <div class="stat-box">
                <div class="stat-label">Total Updates</div>
                <div class="stat-value">{stats['total']}</div>
            </div>
            <div class="stat-box">
                <div class="stat-label">Successful</div>
                <div class="stat-value" style="color: #28a745;">{stats['successful']}</div>
            </div>
            <div class="stat-box">
                <div class="stat-label">Partial/Failed</div>
                <div class="stat-value" style="color: #dc3545;">{stats['partial'] + stats['failed']}</div>
            </div>
            <div class="stat-box">
                <div class="stat-label">Success Rate</div>
                <div class="stat-value rate">{stats['success_rate']:.1f}%</div>
            </div>
        </div>

        <div class="section-title">Last 5 Updates</div>
        <table>
            <thead>
                <tr>
                    <th>Date & Time</th>
                    <th>Status</th>
                    <th>Headline Updated</th>
                </tr>
            </thead>
            <tbody>
                {execution_rows}
            </tbody>
        </table>

        <div class="footer">
            <p>Naukri Profile Automation • {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}</p>
            <p>This is an automated report. Please do not reply to this email.</p>
        </div>
    </div>
</body>
</html>
        """
        return html

    def send_email(self, subject, html_body):
        """Send email with HTML body."""
        if not self.sender_password:
            logger.error("EMAIL_PASSWORD not configured. Cannot send email.")
            return False

        try:
            msg = MIMEMultipart("alternative")
            msg["Subject"] = subject
            msg["From"] = self.sender_email
            msg["To"] = self.recipient_email

            part = MIMEText(html_body, "html")
            msg.attach(part)

            with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
                server.login(self.sender_email, self.sender_password)
                server.sendmail(
                    self.sender_email,
                    self.recipient_email,
                    msg.as_string()
                )

            logger.info(f"Email sent successfully to {self.recipient_email}")
            return True

        except Exception as e:
            logger.error(f"Failed to send email: {str(e)}")
            return False

    def send_digest(self):
        """Generate and send the digest email."""
        logger.info("Generating email digest...")

        executions = self.get_last_12_hours_executions()
        stats = self.calculate_statistics(executions)

        # Generate period label
        now = datetime.now()
        twelve_hours_ago = now - timedelta(hours=12)
        period_label = f"Last 12 Hours • {twelve_hours_ago.strftime('%Y-%m-%d %H:%M')} to {now.strftime('%H:%M')}"

        # Generate HTML
        html_body = self.generate_html_report(
            executions,
            stats,
            period_label
        )

        # Determine subject based on success rate
        success_rate = stats["success_rate"]
        if success_rate >= 80:
            emoji = "✓"
        elif success_rate >= 60:
            emoji = "⚠"
        else:
            emoji = "✗"

        subject = f"[Naukri Automation] {emoji} 12-Hour Report • {stats['successful']}/{stats['total']} successful"

        # Send email
        return self.send_email(subject, html_body)


if __name__ == "__main__":
    generator = EmailDigestGenerator()
    if generator.send_digest():
        logger.info("Digest sent successfully")
    else:
        logger.error("Failed to send digest")
