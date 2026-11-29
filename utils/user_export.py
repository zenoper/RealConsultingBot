"""Build the admin workbook without retaining its spreadsheet engine in the bot."""
import asyncio
import json
import sys

_export_lock = asyncio.Lock()


async def build_user_workbook(columns, rows):
    # The old synchronous writer serialized exports. Keep this memory bound while
    # allowing the bot to process other updates during an export.
    async with _export_lock:
        payload = json.dumps([columns, [list(row) for row in rows]]).encode()
        process = await asyncio.create_subprocess_exec(
            sys.executable, __file__,
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
        try:
            workbook, _ = await process.communicate(payload)
        finally:
            if process.returncode is None:
                process.kill()
                await process.communicate()
        if process.returncode:
            # A workbook error may include a private cell value.
            raise RuntimeError(f"Workbook export failed (exit code {process.returncode})")
        return workbook


def write_workbook(columns, data):
    from io import BytesIO
    import pandas as pd
    from openpyxl.utils import get_column_letter
    from openpyxl.styles import Alignment, Font

    # Convert the data to DataFrame with column names
    excel_file = pd.DataFrame(data, columns=columns)

    # Create a BytesIO object
    excel_buffer = BytesIO()

    # Write to Excel with styling
    with pd.ExcelWriter(excel_buffer, engine='openpyxl') as writer:
        excel_file.to_excel(writer, sheet_name='Users', index=False)

        # Access the worksheet to apply styling
        worksheet = writer.sheets['Users']

        # Center alignment style
        center_aligned = Alignment(horizontal='center', vertical='center')

        # Style for headers (centered and bold)
        header_font = Font(bold=True, size=12)

        # Apply styling to all cells including headers
        for row in worksheet.iter_rows():
            for cell in row:
                cell.alignment = center_aligned

        # Apply additional header styling
        for cell in worksheet[1]:
            cell.font = header_font

        # Adjust column widths based on content
        for idx, col in enumerate(excel_file.columns):
            max_length = max(
                max(map(len, excel_file[col].astype(str)), default=0),
                len(str(col))
            )
            adjusted_width = max_length + 3
            worksheet.column_dimensions[get_column_letter(idx + 1)].width = adjusted_width

        # Freeze the header row
        worksheet.freeze_panes = 'A2'

    # Reset buffer position to start
    excel_buffer.seek(0)
    return excel_buffer.getvalue()


if __name__ == "__main__":
    columns, data = json.load(sys.stdin.buffer)
    sys.stdout.buffer.write(write_workbook(columns, data))
