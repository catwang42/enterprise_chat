import { FC } from 'react';

interface INotFoundProps {}

export const NOT_FOUND_PATH = '*';

const NotFound: FC<INotFoundProps> = () => <div>Not Found Page</div>;

NotFound.displayName = 'NotFound';

export default NotFound;
