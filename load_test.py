
import asyncio
import time
import statistics
import httpx

BASE_URL = "http://127.0.0.1:8000"
TOTAL_REQUESTS = 10
CONCURRENT_REQUESTS = 3


async def send_request(client, request_number):
    start_time = time.perf_counter()

    try:
        response = await client.get(BASE_URL + "/")
        latency = time.perf_counter() - start_time

        return {
            "request": request_number,
            "status": response.status_code,
            "latency": latency,
            "success": response.status_code == 200
        }

    except Exception as error:
        latency = time.perf_counter() - start_time

        return {
            "request": request_number,
            "status": "ERROR",
            "latency": latency,
            "success": False,
            "error": repr(error)
        }


async def main():
    print("SecureBank AI Voice Assistant - Load Test")
    print("-" * 45)
    print(f"Total requests: {TOTAL_REQUESTS}")
    print(f"Concurrent requests: {CONCURRENT_REQUESTS}")
    print()

    start_time = time.perf_counter()

    async with httpx.AsyncClient(timeout=30) as client:
        semaphore = asyncio.Semaphore(CONCURRENT_REQUESTS)

        async def limited_request(number):
            async with semaphore:
                return await send_request(client, number)

        results = await asyncio.gather(
            *[
                limited_request(i + 1)
                for i in range(TOTAL_REQUESTS)
            ]
        )

    total_time = time.perf_counter() - start_time

    successful = [r for r in results if r["success"]]
    failed = [r for r in results if not r["success"]]
    latencies = [r["latency"] for r in successful]

    for result in results:
        print(
            f"Request {result['request']}: "
            f"Status={result['status']}, "
            f"Latency={result['latency']:.3f}s"
        )

    if not result["success"]:
        print(f"  Error: {result.get('error', 'Unknown error')}")

    print("\n--- Load Test Summary ---")
    print(f"Successful requests: {len(successful)}")
    print(f"Failed requests: {len(failed)}")
    print(f"Total execution time: {total_time:.3f}s")

    if latencies:
        print(f"Average latency: {statistics.mean(latencies):.3f}s")
        print(f"Maximum latency: {max(latencies):.3f}s")

    print("\nNote: This tests HTTP endpoint concurrency,")
    print("not simultaneous live telephone calls.")


if __name__ == "__main__":
    asyncio.run(main())
