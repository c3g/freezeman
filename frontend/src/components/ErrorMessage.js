import React from "react";
import {Alert} from "antd";

const ErrorMessage = ({title, description, error}) =>
  <Alert
    title={title || "An error occurred"}
    description={
      <>
        {description}
        {error &&
          <>
            {error.message}
            <pre style={{ whiteSpace: "pre-wrap" }}>
              {error.stack}
            </pre>
          </>
        }
      </>
    }
    type="error"
    showIcon
  />;

export default ErrorMessage;
