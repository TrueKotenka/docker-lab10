from flask import Flask, render_template

# Compose mounts the shared HTML here instead of Flask's default templates folder.
app = Flask(__name__, template_folder='/storage')


# Serve the requested root URL and keep /hello as an alias.
@app.route('/')
@app.route('/hello')
def hello_world():
    # Identify this backend in the shared template to demonstrate balancing.
    return render_template('index.html', source_app='app2')


if __name__ == '__main__':
    # Both backends use the same unprivileged port expected by nginx.
    app.run(debug=False, host='0.0.0.0', port=8080)
