
import json
from datetime import datetime

# -----------------------------------
# 1. Sample Customer Data
# -----------------------------------

customers = {
    1: {
        "id": 1,
        "name": "John",
        "email": "john@example.com",
        "follow_up_status": "pending"
    },
    2: {
        "id": 2,
        "name": "Sarah",
        "email": "sarah@example.com",
        "follow_up_status": "pending"
    }
}

# -----------------------------------
# 2. Sample Task Data
# -----------------------------------

tasks = []

# -----------------------------------
# 3. Workflow Execution Logs
# -----------------------------------

execution_logs = []


# -----------------------------------
# 4. Save Execution Logs
# -----------------------------------

def save_logs():
    with open("workflow_logs.json", "w") as file:
        json.dump(execution_logs, file, indent=4)


# -----------------------------------
# 5. Customer Follow-up Workflow
# -----------------------------------

def run_workflow(customer_id):

    start_time = datetime.now()

    log = {
        "customer_id": customer_id,
        "execution_time": start_time.isoformat(),
        "status": "failed",
        "message": ""
    }

    try:

        # Step 1: Find customer
        customer = customers.get(customer_id)

        if customer is None:
            raise ValueError("Customer not found")

        # Step 2: Update customer record
        customer["follow_up_status"] = "scheduled"

        # Step 3: Automatically create follow-up task
        new_task = {
            "task_id": len(tasks) + 1,
            "customer_id": customer_id,
            "title": f"Follow up with {customer['name']}",
            "status": "pending",
            "created_at": datetime.now().isoformat()
        }

        tasks.append(new_task)

        # Step 4: Record successful execution
        log["status"] = "success"
        log["message"] = "Customer updated and follow-up task created."

        print("\nWorkflow executed successfully!")
        print("Updated Customer:", customer)
        print("Created Task:", new_task)

    except Exception as error:

        log["message"] = str(error)

        print("\nWorkflow execution failed!")
        print("Reason:", error)

    finally:

        execution_logs.append(log)
        save_logs()

        print("Execution Log:", log)


# -----------------------------------
# 6. Display Execution History
# -----------------------------------

def show_execution_logs():

    print("\n========== WORKFLOW HISTORY ==========")

    for log in execution_logs:
        print(json.dumps(log, indent=4))


# -----------------------------------
# 7. Run Example Tests
# -----------------------------------

if __name__ == "__main__":

    print("CUSTOMER FOLLOW-UP AUTOMATION")
    print("================================")

    # Test 1: Valid customer
    print("\nTEST 1: Valid Customer")
    run_workflow(1)

    # Test 2: Invalid customer
    print("\nTEST 2: Invalid Customer")
    run_workflow(999)

    # Display execution history
    show_execution_logs()
