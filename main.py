from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.responses import HTMLResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from datetime import date
import os
from database import get_db_connection, init_database
from models import AssetCreate, AssetUpdate, AssetResponse
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter
import mysql.connector
from fastapi.middleware.cors import CORSMiddleware


app = FastAPI()
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Database connection
init_database()

# Mount templates directory
templates = Jinja2Templates(directory="templates")

# HTML Frontend
@app.get("/", response_class=HTMLResponse)
async def read_root():
    with open("templates/index.html", "r") as f:
        return HTMLResponse(content=f.read())

# API Endpoints
@app.post("/assets/", response_model=AssetResponse)
async def create_asset(asset: AssetCreate):
    connection = get_db_connection()
    if not connection:
        raise HTTPException(status_code=500, detail="Database connection failed")
    
    try:
        cursor = connection.cursor(dictionary=True)
        cursor.execute("""
            INSERT INTO assets (name, category, purchase_date, serial_number)
            VALUES (%s, %s, %s, %s)
        """, 
        (asset.name, asset.category, asset.purchase_date, asset.serial_number))
        
        connection.commit()
        asset_id = cursor.lastrowid
        
        cursor.execute("SELECT * FROM assets WHERE id = %s", (asset_id,))
        new_asset = cursor.fetchone()
        
        return AssetResponse(**new_asset)
        
    except mysql.connector.Error as e:
        if e.errno == 1062:  
            raise HTTPException(status_code=400, detail="Serial number already exists")
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        cursor.close()
        connection.close()

@app.get("/assets/", response_model=list[AssetResponse])
async def get_all_assets():
    connection = get_db_connection()
    if not connection:
        raise HTTPException(status_code=500, detail="Database connection failed")
    
    try:
        cursor = connection.cursor(dictionary=True)
        cursor.execute("SELECT * FROM assets ORDER BY id DESC")
        assets = cursor.fetchall()
        return [AssetResponse(**asset) for asset in assets]
    finally:
        cursor.close()
        connection.close()

@app.get("/assets/{asset_id}", response_model=AssetResponse)
async def get_asset(asset_id: int):
    connection = get_db_connection()
    if not connection:
        raise HTTPException(status_code=500, detail="Database connection failed")
    
    try:
        cursor = connection.cursor(dictionary=True)
        cursor.execute("SELECT * FROM assets WHERE id = %s", (asset_id,))
        asset = cursor.fetchone()
        
        if not asset:
            raise HTTPException(status_code=404, detail="Asset not found")
        
        return AssetResponse(**asset)
    finally:
        cursor.close()
        connection.close()

@app.put("/assets/{asset_id}", response_model=AssetResponse)
async def update_asset(asset_id: int, asset_update: AssetUpdate):
    connection = get_db_connection()
    if not connection:
        raise HTTPException(status_code=500, detail="Database connection failed")
    
    try:
        cursor = connection.cursor(dictionary=True)
        
        # Get current asset data
        cursor.execute("SELECT * FROM assets WHERE id = %s", (asset_id,))
        old_data = cursor.fetchone()
        
        if not old_data:
            raise HTTPException(status_code=404, detail="Asset not found")
        
        # Helper function to decide which value to use
        def get_final_value(new_value, old_value):
            if new_value is None:
                return old_value
            if isinstance(new_value, str) and new_value.strip() == "":
                return old_value
            return new_value
        
        # Determine final values for each field
        final_name = get_final_value(asset_update.name, old_data['name'])
        final_category = get_final_value(asset_update.category, old_data['category'])
        final_purchase_date = get_final_value(asset_update.purchase_date, old_data['purchase_date'])
        final_serial_number = get_final_value(asset_update.serial_number, old_data['serial_number'])
        
        print(f"Updating asset {asset_id}:")
        print(f"  Name: {old_data['name']} -> {final_name}")
        print(f"  Category: {old_data['category']} -> {final_category}")
        print(f"  Purchase Date: {old_data['purchase_date']} -> {final_purchase_date}")
        print(f"  Serial: {old_data['serial_number']} -> {final_serial_number}")
        
        # Update the asset
        query = """
            UPDATE assets 
            SET name = %s, category = %s, purchase_date = %s, serial_number = %s 
            WHERE id = %s
        """
        
        cursor.execute(query, (
            final_name,
            final_category, 
            final_purchase_date,
            final_serial_number,
            asset_id
        ))
        connection.commit()
        
        # Return updated asset
        cursor.execute("SELECT * FROM assets WHERE id = %s", (asset_id,))
        updated_asset = cursor.fetchone()
        
        return AssetResponse(**updated_asset)
        
    except mysql.connector.Error as e:
        if e.errno == 1062:
            raise HTTPException(status_code=400, detail="Serial number already exists")
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")
    finally:
        cursor.close()
        connection.close()

@app.delete("/assets/{asset_id}")
async def delete_asset(asset_id: int):
    connection = get_db_connection()
    if not connection:
        raise HTTPException(status_code=500, detail="Database connection failed")
    
    try:
        cursor = connection.cursor()
        cursor.execute("DELETE FROM assets WHERE id = %s", (asset_id,))
        connection.commit()
        
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Asset not found")
        
        return {"message": "Asset deleted successfully"}
    finally:
        cursor.close()
        connection.close()

def generate_pdf_report():
    """Background task to generate PDF report"""
    connection = get_db_connection()
    if not connection:
        return
    
    try:
        cursor = connection.cursor(dictionary=True)
        cursor.execute("SELECT * FROM assets ORDER BY id")
        assets = cursor.fetchall()
        
        # Create PDF
        filename = f"assets_report_{date.today()}.pdf"
        pdf_path = f"./{filename}"
        
        c = canvas.Canvas(pdf_path, pagesize=letter)
        c.setFont("Helvetica-Bold", 16)
        c.drawString(100, 750, "Assets Report")
        c.setFont("Helvetica", 12)
        
        y_position = 700
        for asset in assets:
            if y_position < 100:
                c.showPage()
                y_position = 750
                c.setFont("Helvetica", 12)
            
            c.drawString(100, y_position, f"ID: {asset['id']}")
            c.drawString(100, y_position - 20, f"Name: {asset['name']}")
            c.drawString(100, y_position - 40, f"Category: {asset['category']}")
            c.drawString(100, y_position - 60, f"Purchase Date: {asset['purchase_date']}")
            c.drawString(100, y_position - 80, f"Serial: {asset['serial_number']}")
            y_position -= 120
        
        c.save()
        return pdf_path
        
    finally:
        cursor.close()
        connection.close()

@app.get("/assets/report/pdf")
async def generate_assets_report(background_tasks: BackgroundTasks):
    background_tasks.add_task(generate_pdf_report)
    return {"message": "PDF report generation started in background"}

@app.get("/download/report")
async def download_report():
    filename = f"assets_report_{date.today()}.pdf"
    pdf_path = f"./{filename}"
    
    if os.path.exists(pdf_path):
        return FileResponse(path=pdf_path, filename=filename, media_type='application/pdf')
    else:
        raise HTTPException(status_code=404, detail="Report not found. Generate it first.")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)