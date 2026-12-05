
from workflow_automation import (
    run_workflow,
    customers,
    tasks,
    execution_logs,
    show_execution_logs
)


# -----------------------------------
# 1. Simulate Payment Event
# -----------------------------------

def simulate_payment_event(payment_id, customer_id, amount, status):

    print("\n========== PAYMENT EVENT ==========")

    payment = {
        "payment_id": payment_id,
        "customer_id": customer_id,
        "amount": amount,
        "status": status
    }

    print("Payment Received:", payment)

    # Only successful payments trigger automation
    if status.lower() == "paid":

        print("\nPayment successful!")
        print("Automatically triggering workflow...")

        run_workflow(customer_id)

    else:
        print("\nPayment not completed.")
        print("Workflow was not triggered.")


# -----------------------------------
# 2. Test Payment Events
# -----------------------------------

if __name__ == "__main__":

    # Test 1: Successful payment
    simulate_payment_event(
        payment_id=101,
        customer_id=1,
        amount=5000,
        status="paid"
    )

    # Test 2: Pending payment
    simulate_payment_event(
        payment_id=102,
        customer_id=2,
        amount=3000,
        status="pending"
    )

    # Test 3: Payment for invalid customer
    simulate_payment_event(
        payment_id=103,
        customer_id=999,
        amount=2000,
        status="paid"
    )

    # Display final results
    print("\n========== FINAL CUSTOMER RECORDS ==========")
    print(customers)

    print("\n========== CREATED TASKS ==========")
    print(tasks)

    # Display workflow history
    show_execution_logs()
